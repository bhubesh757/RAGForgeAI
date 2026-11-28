"""Every protected route family rejects missing or invalid credentials with a 401 envelope."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest

from app.core.config import Settings
from tests.conftest import RegisterUser
from tests.security.conftest import API, bounded_request

P = str(uuid.uuid4())
K = str(uuid.uuid4())
D = str(uuid.uuid4())
F = str(uuid.uuid4())
R = str(uuid.uuid4())
S = str(uuid.uuid4())
M = str(uuid.uuid4())

PROTECTED_ROUTES: list[tuple[str, str]] = [
    ("GET", "/auth/me"),
    ("GET", "/projects"),
    ("POST", "/projects"),
    ("GET", f"/projects/{P}"),
    ("PATCH", f"/projects/{P}"),
    ("DELETE", f"/projects/{P}"),
    ("GET", f"/projects/{P}/overview"),
    ("GET", "/embedding-providers"),
    ("GET", "/llm-providers"),
    ("GET", "/node-types"),
    ("GET", f"/projects/{P}/knowledge-bases"),
    ("POST", f"/projects/{P}/knowledge-bases"),
    ("GET", f"/projects/{P}/knowledge-bases/{K}"),
    ("PATCH", f"/projects/{P}/knowledge-bases/{K}"),
    ("DELETE", f"/projects/{P}/knowledge-bases/{K}"),
    ("GET", f"/projects/{P}/knowledge-bases/{K}/documents"),
    ("POST", f"/projects/{P}/knowledge-bases/{K}/documents"),
    ("GET", f"/projects/{P}/knowledge-bases/{K}/documents/{D}"),
    ("DELETE", f"/projects/{P}/knowledge-bases/{K}/documents/{D}"),
    ("POST", f"/projects/{P}/knowledge-bases/{K}/documents/{D}/reindex"),
    ("GET", f"/projects/{P}/knowledge-bases/{K}/documents/{D}/chunks"),
    ("POST", f"/projects/{P}/knowledge-bases/{K}/search"),
    ("GET", f"/projects/{P}/flows"),
    ("POST", f"/projects/{P}/flows"),
    ("GET", f"/projects/{P}/flows/{F}"),
    ("PUT", f"/projects/{P}/flows/{F}"),
    ("DELETE", f"/projects/{P}/flows/{F}"),
    ("POST", f"/projects/{P}/flows/{F}/validate"),
    ("GET", f"/projects/{P}/flows/{F}/versions"),
    ("POST", f"/projects/{P}/flows/{F}/versions"),
    ("GET", f"/projects/{P}/flows/{F}/versions/1"),
    ("POST", f"/projects/{P}/flows/{F}/versions/1/restore"),
    ("POST", f"/projects/{P}/flows/{F}/runs"),
    ("GET", f"/projects/{P}/runs"),
    ("GET", f"/projects/{P}/runs/{R}"),
    ("GET", f"/projects/{P}/runs/{R}/events"),
    ("GET", f"/projects/{P}/runs/{R}/stream"),
    ("POST", f"/projects/{P}/runs/{R}/cancel"),
    ("GET", f"/projects/{P}/playground/sessions"),
    ("POST", f"/projects/{P}/playground/sessions"),
    ("DELETE", f"/projects/{P}/playground/sessions/{S}"),
    ("GET", f"/projects/{P}/playground/sessions/{S}/messages"),
    ("POST", f"/projects/{P}/playground/sessions/{S}/messages"),
    ("DELETE", f"/projects/{P}/playground/sessions/{S}/messages"),
    ("POST", f"/projects/{P}/playground/sessions/{S}/messages/{M}/feedback"),
]

BAD_TOKEN_SECRET = "an-entirely-different-signing-secret-0123456789"


def _forge(settings: Settings, **overrides: object) -> str:
    """Build a token signed with the real secret, overriding selected claims."""
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "typ": "access",
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), settings.jwt_algorithm)


async def _request(
    client: httpx.AsyncClient, method: str, path: str, headers: dict[str, str] | None = None
) -> httpx.Response:
    body: dict[str, object] | None = {} if method in {"POST", "PUT", "PATCH"} else None
    return await bounded_request(client, method, f"{API}{path}", json=body, headers=headers)


def _assert_unauthenticated(response: httpx.Response) -> None:
    assert response.status_code == 401, (response.status_code, response.text)
    error = response.json()["error"]
    assert error["code"] == "unauthenticated"
    assert error["request_id"]


@pytest.mark.integration
@pytest.mark.parametrize(("method", "path"), PROTECTED_ROUTES)
async def test_protected_route_requires_token(
    client: httpx.AsyncClient, method: str, path: str
) -> None:
    _assert_unauthenticated(await _request(client, method, path))


@pytest.mark.integration
@pytest.mark.parametrize(("method", "path"), PROTECTED_ROUTES)
async def test_protected_route_rejects_garbage_token(
    client: httpx.AsyncClient, method: str, path: str
) -> None:
    headers = {"Authorization": "Bearer not.a.jwt"}
    _assert_unauthenticated(await _request(client, method, path, headers))


@pytest.mark.integration
@pytest.mark.parametrize(
    "token_kind", ["alg_none", "wrong_secret", "expired", "wrong_type", "unknown_user", "no_sub"]
)
async def test_forged_or_stale_tokens_rejected(
    client: httpx.AsyncClient, settings: Settings, token_kind: str
) -> None:
    sub = str(uuid.uuid4())
    now = datetime.now(UTC)
    tokens = {
        "alg_none": jwt.encode(
            {"sub": sub, "iat": now, "exp": now + timedelta(minutes=5), "typ": "access"},
            key=None,
            algorithm="none",
        ),
        "wrong_secret": jwt.encode(
            {"sub": sub, "iat": now, "exp": now + timedelta(minutes=5), "typ": "access"},
            BAD_TOKEN_SECRET,
            "HS256",
        ),
        "expired": _forge(settings, exp=now - timedelta(seconds=1), iat=now - timedelta(hours=1)),
        "wrong_type": _forge(settings, typ="refresh"),
        "unknown_user": _forge(settings),
        "no_sub": _forge(settings, sub=None),
    }
    response = await client.get(
        f"{API}/auth/me", headers={"Authorization": f"Bearer {tokens[token_kind]}"}
    )
    _assert_unauthenticated(response)


@pytest.mark.integration
async def test_login_failure_does_not_reveal_which_field_was_wrong(
    client: httpx.AsyncClient, register_user: RegisterUser
) -> None:
    await register_user(email="enum@example.com", password="correct-horse-battery")
    wrong_password = await client.post(
        f"{API}/auth/login", json={"email": "enum@example.com", "password": "wrong-password-1"}
    )
    unknown_user = await client.post(
        f"{API}/auth/login", json={"email": "nobody@example.com", "password": "wrong-password-1"}
    )
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json()["error"]["message"] == unknown_user.json()["error"]["message"]


@pytest.mark.integration
async def test_register_rejects_short_password(
    client: httpx.AsyncClient, settings: Settings
) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={
            "email": "short@example.com",
            "password": "x" * (settings.min_password_length - 1),
            "display_name": "short",
        },
    )
    assert response.status_code == 422, response.text


@pytest.mark.integration
async def test_password_hash_never_returned(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    response = await client.get(f"{API}/auth/me", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.text.lower()
    assert "password" not in body
    assert "$argon2" not in body
