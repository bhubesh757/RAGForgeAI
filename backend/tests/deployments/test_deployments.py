"""Deployment CRUD, tenant isolation and synchronous public invocation."""

import asyncio
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api_keys.rate_limit import RateLimitedError, SlidingWindowRateLimiter
from app.core.config import Settings
from app.db.models import Job, Run, RunSource, RunStatus
from app.deployments import execution
from app.deployments.service import slugify
from tests.api.helpers import API, create_project, linear_graph_json
from tests.api_keys.helpers import bearer, create_api_key, create_deployment, create_versioned_flow
from tests.conftest import RegisterUser

pytestmark = pytest.mark.integration

UPPER_GRAPH = linear_graph_json(
    [
        {
            "id": "upper",
            "type": "core.text_transform",
            "config": {"operation": "uppercase"},
        }
    ]
)


async def _setup(
    client: httpx.AsyncClient, headers: dict[str, str], graph: dict[str, Any] | None = None
) -> tuple[str, str, dict[str, Any], str]:
    pid = await create_project(client, headers)
    flow_id, version = await create_versioned_flow(client, headers, pid, graph or UPPER_GRAPH)
    _, token = await create_api_key(client, headers, pid)
    return pid, flow_id, version, token


async def test_crud_and_version_pinning(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid, flow_id, v1, _ = await _setup(client, auth_headers)
    deployment = await create_deployment(client, auth_headers, pid, flow_id, name="Support Bot!")
    assert deployment["slug"] == "support-bot"
    assert deployment["flow_version_id"] == v1["id"]
    assert deployment["flow_version_number"] == 1
    assert deployment["status"] == "active"
    assert deployment["invocation_count"] == 0
    assert deployment["last_invoked_at"] is None
    assert deployment["invoke_url"] == "http://test/api/v1/public/deployments/support-bot/invoke"

    # A second deployment with the same name gets a unique slug.
    second = await create_deployment(client, auth_headers, pid, flow_id, name="Support Bot!")
    assert second["slug"] != "support-bot"
    assert second["slug"].startswith("support-bot-")

    duplicate = await client.post(
        f"{API}/projects/{pid}/deployments",
        json={"flow_id": flow_id, "name": "x", "slug": "support-bot"},
        headers=auth_headers,
    )
    assert duplicate.status_code == 409
    bad_slug = await client.post(
        f"{API}/projects/{pid}/deployments",
        json={"flow_id": flow_id, "name": "x", "slug": "Bad Slug"},
        headers=auth_headers,
    )
    assert bad_slug.status_code == 422

    v2 = await client.post(
        f"{API}/projects/{pid}/flows/{flow_id}/versions", json={}, headers=auth_headers
    )
    url = f"{API}/projects/{pid}/deployments/{deployment['id']}"
    patched = await client.patch(
        url,
        json={"flow_version_id": v2.json()["id"], "status": "paused", "name": "Renamed"},
        headers=auth_headers,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["flow_version_number"] == 2
    assert patched.json()["status"] == "paused"
    assert patched.json()["name"] == "Renamed"
    foreign_version = await client.patch(
        url, json={"flow_version_id": str(uuid.uuid4())}, headers=auth_headers
    )
    assert foreign_version.status_code == 404

    listing = await client.get(f"{API}/projects/{pid}/deployments", headers=auth_headers)
    assert {item["id"] for item in listing.json()["items"]} == {deployment["id"], second["id"]}
    assert (await client.delete(url, headers=auth_headers)).status_code == 204
    assert (await client.delete(url, headers=auth_headers)).status_code == 404


async def test_flow_without_versions_cannot_be_deployed(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    flow = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "F", "graph": linear_graph_json()},
        headers=auth_headers,
    )
    response = await client.post(
        f"{API}/projects/{pid}/deployments",
        json={"flow_id": flow.json()["id"], "name": "x"},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"]["code"] == "flow_has_no_versions"


async def test_tenant_isolation(client: httpx.AsyncClient, register_user: RegisterUser) -> None:
    alice = await register_user(email="alice-dep@example.com")
    bob = await register_user(email="bob-dep@example.com")
    pid, flow_id, _, _ = await _setup(client, alice)
    deployment = await create_deployment(client, alice, pid, flow_id)
    bob_pid = await create_project(client, bob)
    url = f"{API}/projects/{pid}/deployments"
    assert (await client.get(url, headers=bob)).status_code == 404
    assert (
        await client.patch(f"{url}/{deployment['id']}", json={}, headers=bob)
    ).status_code == 404
    assert (await client.delete(f"{url}/{deployment['id']}", headers=bob)).status_code == 404
    # Bob cannot deploy Alice's flow from his own project.
    stolen = await client.post(
        f"{API}/projects/{bob_pid}/deployments",
        json={"flow_id": flow_id, "name": "steal"},
        headers=bob,
    )
    assert stolen.status_code == 404
    assert (
        await client.patch(
            f"{API}/projects/{bob_pid}/deployments/{deployment['id']}", json={}, headers=bob
        )
    ).status_code == 404


async def test_invoke_end_to_end_records_run(
    client: httpx.AsyncClient, auth_headers: dict[str, str], db_session: AsyncSession
) -> None:
    pid, flow_id, _, token = await _setup(client, auth_headers)
    deployment = await create_deployment(client, auth_headers, pid, flow_id, slug="upper-e2e")
    invoke = f"{API}/public/deployments/upper-e2e/invoke"

    # Inputs may be keyed by Input node name ("q") or node id ("in").
    by_name = await client.post(invoke, json={"inputs": {"q": "hello"}}, headers=bearer(token))
    assert by_name.status_code == 200, by_name.text
    body = by_name.json()
    assert body["status"] == "succeeded"
    assert body["outputs"] == {"out": "HELLO"}
    assert body["error"] is None
    by_id = await client.post(invoke, json={"inputs": {"in": "abc"}}, headers=bearer(token))
    assert by_id.json()["outputs"] == {"out": "ABC"}

    # The run is listed in Runs with traces, and no worker job is left behind.
    detail = await client.get(f"{API}/projects/{pid}/runs/{body['run_id']}", headers=auth_headers)
    assert detail.status_code == 200
    run = detail.json()
    assert run["source"] == RunSource.DEPLOYMENT.value
    assert run["flow_id"] == flow_id
    assert run["flow_version"] == 1
    assert {n["node_id"]: n["status"] for n in run["node_runs"]} == {
        "in": "succeeded",
        "upper": "succeeded",
        "out": "succeeded",
    }
    assert (await db_session.scalars(select(Job))).all() == []

    refreshed = await client.get(f"{API}/projects/{pid}/deployments", headers=auth_headers)
    item = next(i for i in refreshed.json()["items"] if i["id"] == deployment["id"])
    assert item["invocation_count"] == 2
    assert item["last_invoked_at"] is not None


async def test_invoke_validation_and_status(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid, flow_id, _, token = await _setup(client, auth_headers)
    deployment = await create_deployment(client, auth_headers, pid, flow_id, slug="validate-me")
    invoke = f"{API}/public/deployments/validate-me/invoke"
    missing = await client.post(invoke, json={"inputs": {}}, headers=bearer(token))
    assert missing.status_code == 422
    unknown = await client.post(invoke, json={"inputs": {"nope": "x"}}, headers=bearer(token))
    assert unknown.status_code == 422
    not_found = await client.post(
        f"{API}/public/deployments/does-not-exist/invoke",
        json={"inputs": {"q": "x"}},
        headers=bearer(token),
    )
    assert not_found.status_code == 404

    await client.patch(
        f"{API}/projects/{pid}/deployments/{deployment['id']}",
        json={"status": "paused"},
        headers=auth_headers,
    )
    paused = await client.post(invoke, json={"inputs": {"q": "x"}}, headers=bearer(token))
    assert paused.status_code == 409
    assert paused.json()["error"]["code"] == "deployment_paused"
    await client.patch(
        f"{API}/projects/{pid}/deployments/{deployment['id']}",
        json={"status": "active"},
        headers=auth_headers,
    )
    resumed = await client.post(invoke, json={"inputs": {"q": "x"}}, headers=bearer(token))
    assert resumed.status_code == 200
    listing = await client.get(f"{API}/projects/{pid}/deployments", headers=auth_headers)
    assert listing.json()["items"][0]["invocation_count"] == 1


async def test_rate_limit_per_key(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "deployment_rate_limit_requests", 2)
    pid, flow_id, _, token = await _setup(client, auth_headers)
    _, other_token = await create_api_key(client, auth_headers, pid)
    await create_deployment(client, auth_headers, pid, flow_id, slug="limited")
    invoke = f"{API}/public/deployments/limited/invoke"
    body = {"inputs": {"q": "x"}}
    for _ in range(2):
        assert (await client.post(invoke, json=body, headers=bearer(token))).status_code == 200
    limited = await client.post(invoke, json=body, headers=bearer(token))
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
    assert "retry_after_seconds" in limited.json()["error"]["details"]
    # Limits are per key.
    assert (await client.post(invoke, json=body, headers=bearer(other_token))).status_code == 200


def test_sliding_window_limiter_unit() -> None:
    now = [100.0]
    limiter = SlidingWindowRateLimiter(clock=lambda: now[0])
    limiter.hit("k", limit=2, window=10)
    limiter.hit("k", limit=2, window=10)
    with pytest.raises(RateLimitedError):
        limiter.hit("k", limit=2, window=10)
    limiter.hit("other", limit=2, window=10)
    now[0] += 10.01
    limiter.hit("k", limit=2, window=10)


def test_slugify() -> None:
    assert slugify("Support Bot!") == "support-bot"
    assert slugify("A") == "a-deployment"
    assert slugify("!!!") == "deployment"
    assert len(slugify("x" * 100)) == 48


async def test_sync_run_timeout_requests_cancellation(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    pid, flow_id, _, _ = await _setup(client, auth_headers)
    async with session_factory() as session:
        from app.flows.schema import FlowGraph

        run = await execution.create_sync_run(
            session,
            project_id=uuid.UUID(pid),
            graph=FlowGraph.model_validate(UPPER_GRAPH),
            inputs={"in": "x"},
            source=RunSource.FLOW,
            flow_id=uuid.UUID(flow_id),
            flow_version=1,
            settings=settings,
        )
        await session.commit()

    async def _slow(*_: Any, **__: Any) -> None:
        await asyncio.sleep(30)

    monkeypatch.setattr(execution, "execute_run", _slow)
    monkeypatch.setattr(settings, "deployment_cancel_grace_seconds", 0.05)
    result = await execution.execute_sync_run(run.id, session_factory, settings, 0.05)
    assert result.timed_out is True
    async with session_factory() as session:
        stored = await session.scalar(select(Run).where(Run.id == run.id))
    assert stored is not None
    assert stored.cancel_requested is True
    assert stored.status == RunStatus.CANCELLED
    assert stored.error == {"code": "invoke_timeout", "message": stored.error["message"]}
