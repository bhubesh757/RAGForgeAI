"""usage_daily counters, public-chat limits and per-key rate limits."""

import uuid
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.api_keys import rate_limit
from app.api_keys.rate_limit import (
    DailyCapReachedError,
    RateLimitedError,
    SlidingWindowRateLimiter,
)
from app.core.config import Settings
from app.db.models import Deployment, UsageDaily
from app.usage import limits, service
from tests.api.helpers import API, create_project
from tests.api_keys.helpers import (
    bearer,
    create_api_key,
    create_deployment,
    create_versioned_flow,
)

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _reset_limiters() -> None:
    rate_limit.api_key_rate_limiter.reset()
    rate_limit.public_chat_rate_limiter.reset()


async def _deployment(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> tuple[str, uuid.UUID, str]:
    pid = await create_project(client, headers)
    flow_id, _ = await create_versioned_flow(client, headers, pid)
    deployment = await create_deployment(client, headers, pid, flow_id, slug="usage-bot")
    return pid, uuid.UUID(deployment["id"]), "usage-bot"


def _request(ip: str = "1.2.3.4", xff: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request(
        {"type": "http", "headers": headers, "client": (ip, 1), "method": "POST", "path": "/"}
    )


async def test_record_usage_upserts_one_row_per_combination(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid, did, _ = await _deployment(client, auth_headers)
    project_id = uuid.UUID(pid)
    for ok, tokens in [(True, None), (False, None), (True, 5), (True, 7)]:
        await service.record_usage(
            db_session,
            project_id=project_id,
            deployment_id=did,
            api_key_id=None,
            channel="share",
            ok=ok,
            tokens=tokens,
        )
    await service.record_usage(
        db_session,
        project_id=project_id,
        deployment_id=did,
        api_key_id=None,
        channel="api",
        ok=True,
        tokens=None,
    )
    await service.record_usage(
        db_session,
        project_id=project_id,
        deployment_id=None,
        api_key_id=None,
        channel="playground",
        ok=True,
        tokens=None,
    )
    await service.record_usage(
        db_session,
        project_id=project_id,
        deployment_id=None,
        api_key_id=None,
        channel="playground",
        ok=True,
        tokens=None,
    )
    await db_session.commit()
    rows = {(r.channel, r.deployment_id): r for r in await db_session.scalars(select(UsageDaily))}
    assert len(rows) == 3  # NULL deployment collides too
    share = rows[("share", did)]
    assert (share.requests, share.errors, share.tokens) == (4, 1, 12)
    assert rows[("playground", None)].requests == 2
    assert rows[("api", did)].tokens is None
    assert share.day == service.today()


async def test_get_today_ignores_other_days_channels_and_deployments(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid, did, _ = await _deployment(client, auth_headers)
    assert await service.get_today(db_session, deployment_id=did, channel="share") == 0
    for _ in range(3):
        await service.record_usage(
            db_session,
            project_id=uuid.UUID(pid),
            deployment_id=did,
            api_key_id=None,
            channel="share",
            ok=True,
            tokens=None,
        )
    db_session.add(
        UsageDaily(
            project_id=uuid.UUID(pid),
            deployment_id=did,
            channel="share",
            day=date.today() - timedelta(days=2),
            requests=50,
            errors=0,
        )
    )
    await db_session.flush()
    assert await service.get_today(db_session, deployment_id=did, channel="share") == 3
    assert await service.get_today(db_session, deployment_id=did, channel="api") == 0
    assert await service.get_today(db_session, deployment_id=uuid.uuid4(), channel="share") == 0


def test_sliding_window_remaining_headers_and_prune() -> None:
    now = [0.0]
    limiter = SlidingWindowRateLimiter(clock=lambda: now[0])
    assert limiter.hit("k", limit=2, window=10) == 1
    assert limiter.hit("k", limit=2, window=10) == 0
    with pytest.raises(RateLimitedError) as info:
        limiter.hit("k", limit=2, window=10)
    assert info.value.headers["Retry-After"] == "10"
    assert info.value.headers["X-RateLimit-Remaining"] == "0"
    assert info.value.details is not None
    assert info.value.details["limit"] == 2
    now[0] = 11.0
    assert limiter.hit("k", limit=2, window=10) == 1


async def _enforce(
    db: AsyncSession, settings: Settings, did: uuid.UUID, request: Request, **kw: int
) -> None:
    await limits.enforce_public_chat(
        request,
        db,
        settings,
        share_id=uuid.uuid5(uuid.NAMESPACE_URL, "share"),
        deployment_id=did,
        rate_limit_per_min=kw.get("rate", 30),
        daily_message_cap=kw.get("cap", 200),
    )


async def test_per_ip_limit_then_other_ip_still_served(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    settings: Settings,
) -> None:
    _, did, _ = await _deployment(client, auth_headers)
    s = settings.model_copy(update={"public_chat_ip_rate_per_min": 3})
    for _ in range(3):
        await _enforce(db_session, s, did, _request("5.5.5.5"))
    with pytest.raises(RateLimitedError) as info:
        await _enforce(db_session, s, did, _request("5.5.5.5"))
    assert info.value.code == "rate_limited"
    assert "Retry-After" in info.value.headers
    await _enforce(db_session, s, did, _request("6.6.6.6"))


async def test_forged_forwarded_for_cannot_bypass_ip_limit(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    settings: Settings,
) -> None:
    _, did, _ = await _deployment(client, auth_headers)
    # No trusted proxy: the header is ignored, so rotating it does not help.
    s = settings.model_copy(update={"public_chat_ip_rate_per_min": 2, "trusted_proxy_count": 0})
    await _enforce(db_session, s, did, _request("5.5.5.5", "9.9.9.1"))
    await _enforce(db_session, s, did, _request("5.5.5.5", "9.9.9.2"))
    with pytest.raises(RateLimitedError):
        await _enforce(db_session, s, did, _request("5.5.5.5", "9.9.9.3"))
    # One trusted proxy: only the last entry counts; prepended junk is ignored.
    rate_limit.public_chat_rate_limiter.reset()
    s1 = s.model_copy(update={"trusted_proxy_count": 1})
    await _enforce(db_session, s1, did, _request("10.0.0.1", "1.1.1.1, 7.7.7.7"))
    await _enforce(db_session, s1, did, _request("10.0.0.1", "2.2.2.2, 7.7.7.7"))
    with pytest.raises(RateLimitedError):
        await _enforce(db_session, s1, did, _request("10.0.0.1", "3.3.3.3, 7.7.7.7"))


async def test_per_share_and_global_limits(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    settings: Settings,
) -> None:
    _, did, _ = await _deployment(client, auth_headers)
    s = settings.model_copy(update={"public_chat_ip_rate_per_min": 100})
    for i in range(2):
        await _enforce(db_session, s, did, _request(f"7.7.7.{i}"), rate=2)
    with pytest.raises(RateLimitedError):
        await _enforce(db_session, s, did, _request("7.7.7.9"), rate=2)
    # A share cannot raise its own limit above the global maximum.
    rate_limit.public_chat_rate_limiter.reset()
    capped = s.model_copy(update={"public_chat_max_rate_per_min": 1})
    await _enforce(db_session, capped, did, _request("8.8.8.1"), rate=9999)
    with pytest.raises(RateLimitedError):
        await _enforce(db_session, capped, did, _request("8.8.8.2"), rate=9999)
    rate_limit.public_chat_rate_limiter.reset()
    tight = s.model_copy(update={"public_chat_global_rate_per_min": 2})
    await _enforce(db_session, tight, did, _request("8.8.8.1"))
    await _enforce(db_session, tight, did, _request("8.8.8.2"))
    with pytest.raises(RateLimitedError):
        await _enforce(db_session, tight, did, _request("8.8.8.3"))


async def test_daily_cap_survives_limiter_reset_and_restart(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    settings: Settings,
) -> None:
    pid, did, _ = await _deployment(client, auth_headers)
    for _ in range(3):
        await _enforce(db_session, settings, did, _request(), cap=3)
        await service.record_usage(
            db_session,
            project_id=uuid.UUID(pid),
            deployment_id=did,
            api_key_id=None,
            channel="share",
            ok=True,
            tokens=None,
        )
    await db_session.commit()
    rate_limit.public_chat_rate_limiter.reset()  # simulates a process restart
    with pytest.raises(DailyCapReachedError) as info:
        await _enforce(db_session, settings, did, _request(), cap=3)
    assert info.value.code == "daily_cap_reached"
    assert info.value.status_code == 429
    assert info.value.details is not None
    assert info.value.details["retry_after_seconds"] > 0
    assert int(info.value.headers["Retry-After"]) > 0
    # The configured cap is clamped by the global maximum.
    tight = settings.model_copy(update={"public_chat_max_daily_cap": 2})
    with pytest.raises(DailyCapReachedError):
        await _enforce(db_session, tight, did, _request("9.9.9.9"), cap=10_000)


async def test_limits_fail_closed_when_the_database_errors(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, did, _ = await _deployment(client, auth_headers)

    async def boom(*_a: object, **_k: object) -> int:
        raise OperationalError("select", {}, Exception("db down"))

    monkeypatch.setattr(service, "get_today", boom)
    with pytest.raises(limits.LimitsUnavailableError) as info:
        await _enforce(db_session, settings, did, _request())
    assert info.value.status_code == 503


async def test_per_key_rate_limit_headers_and_clamp(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid, _, slug = await _deployment(client, auth_headers)
    key, token = await create_api_key(client, auth_headers, pid)
    assert key["rate_limit_per_minute"] is None

    patched = await client.patch(
        f"{API}/projects/{pid}/api-keys/{key['id']}",
        json={"rate_limit_per_minute": 2},
        headers=auth_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["rate_limit_per_minute"] == 2
    invoke = f"{API}/public/deployments/{slug}/invoke"
    first = await client.post(invoke, json={"inputs": {"q": "a"}}, headers=bearer(token))
    assert first.status_code == 200, first.text
    assert first.headers["x-ratelimit-limit"] == "2"
    assert first.headers["x-ratelimit-remaining"] == "1"
    second = await client.post(invoke, json={"inputs": {"q": "a"}}, headers=bearer(token))
    assert second.headers["x-ratelimit-remaining"] == "0"
    third = await client.post(invoke, json={"inputs": {"q": "a"}}, headers=bearer(token))
    assert third.status_code == 429
    assert third.json()["error"]["code"] == "rate_limited"

    too_high = await client.patch(
        f"{API}/projects/{pid}/api-keys/{key['id']}",
        json={"rate_limit_per_minute": 10_000},
        headers=auth_headers,
    )
    assert too_high.status_code == 422
    cleared = await client.patch(
        f"{API}/projects/{pid}/api-keys/{key['id']}",
        json={"rate_limit_per_minute": None},
        headers=auth_headers,
    )
    assert cleared.json()["rate_limit_per_minute"] is None
    zero = await client.patch(
        f"{API}/projects/{pid}/api-keys/{key['id']}",
        json={"rate_limit_per_minute": 0},
        headers=auth_headers,
    )
    assert zero.status_code == 422


async def test_per_key_limit_is_isolated_to_its_project(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: object
) -> None:
    pid, _, _ = await _deployment(client, auth_headers)
    key, _ = await create_api_key(client, auth_headers, pid)
    other = await register_user("mallory@example.com")  # type: ignore[operator]
    response = await client.patch(
        f"{API}/projects/{pid}/api-keys/{key['id']}",
        json={"rate_limit_per_minute": 1},
        headers=other,
    )
    assert response.status_code == 404


async def test_deployment_deletion_cascades_usage_rows(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid, did, _ = await _deployment(client, auth_headers)
    await service.record_usage(
        db_session,
        project_id=uuid.UUID(pid),
        deployment_id=did,
        api_key_id=None,
        channel="api",
        ok=True,
        tokens=None,
    )
    await db_session.commit()
    deleted = await client.delete(f"{API}/projects/{pid}/deployments/{did}", headers=auth_headers)
    assert deleted.status_code == 204
    db_session.expire_all()
    assert (await db_session.scalars(select(UsageDaily))).all() == []
    assert await db_session.get(Deployment, did) is None
