#!/usr/bin/env python3
"""Seed a RAGForge demo workspace on a running API (stdlib only, Python 3.12+).

Creates, idempotently where cheap:
  1. an account (register; logs in if the email already exists),
  2. the project "RAGForge Demo (Gemini)",
  3. a personal Gemini LLM key "Demo Gemini key" (only if GEMINI_API_KEY is set; otherwise the
     server's built-in Gemini key is used when the operator configured one),
  4. a knowledge base (embedding provider "gemini" when Gemini is available) with the fixture,
  5. flows from every available flow template (skipped with a warning if unsupported),
  6. an API key (scopes invoke + mcp) and a deployment of the Agentic RAG flow,
  7. one playground question with its answer and citation count,
  8. the one-click sample project ("RAGForge Handbook (sample)") via ``POST /projects/sample``;
     its seeding logic lives in the backend service ``app.projects.sample`` (this script only
     calls the API). ``--sample-only`` runs just this step.

Environment (required unless --dry-run):
  RAGFORGE_DEMO_EMAIL, RAGFORGE_DEMO_PASSWORD   account used for the demo
  GEMINI_API_KEY                                optional personal key; never printed or logged

Usage:
  python3 infra/scripts/seed_demo.py --api https://ragforge-api-62iu.onrender.com
  python3 infra/scripts/seed_demo.py --dry-run          # only checks GET /health
  python3 infra/scripts/seed_demo.py --sample-only      # account + sample project only

Exit status: 0 on success, 1 on failure, 130 on Ctrl-C.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any
from urllib import error, request

API_PREFIX = "/api/v1"
DEFAULT_API = "http://localhost:8000"
FRONTEND_URL = "https://bhubesh757.github.io/RAGForgeAI/"
FIXTURE_PATH = Path(__file__).resolve().parents[2] / "e2e" / "fixtures" / "ragforge-handbook.txt"

PROJECT_NAME = "RAGForge Demo (Gemini)"
PROJECT_DESCRIPTION = "Seeded by infra/scripts/seed_demo.py (RAGForge v0.2 demo)."
KB_NAME = "RAGForge Handbook (demo)"
PERSONAL_KEY_LABEL = "Demo Gemini key"
GEMINI_PROVIDER = "gemini"
API_KEY_NAME = "Demo seed key"
API_KEY_SCOPES = ["invoke", "mcp"]
DEPLOYMENT_NAME = "Demo: Agentic RAG"
DEPLOYMENT_SLUG = "ragforge-demo-agentic"
DEMO_DISPLAY_NAME = "RAGForge Demo"
PLAYGROUND_QUESTION = "What is the name of the RAGForge mascot?"
PLAYGROUND_SESSION_TITLE = "Demo seed question"

REQUEST_TIMEOUT_SECONDS = 60.0
MAX_ATTEMPTS = 6
BACKOFF_BASE_SECONDS = 2.0
BACKOFF_MAX_SECONDS = 30.0
RETRYABLE_STATUSES = frozenset({502, 503, 504})
DEFAULT_INDEX_TIMEOUT_SECONDS = 300.0
DEFAULT_ANSWER_TIMEOUT_SECONDS = 180.0
POLL_START_SECONDS = 2.0
POLL_MAX_SECONDS = 10.0


class SeedError(Exception):
    """A step failed in a way the operator must act on."""


class ApiError(SeedError):
    """The API returned an error envelope, or was unreachable (status is None)."""

    def __init__(self, status: int | None, code: str, message: str) -> None:
        super().__init__(f"{message} (HTTP {status}, {code})" if status else message)
        self.status = status
        self.code = code


def _backoff(attempt: int) -> float:
    return min(BACKOFF_BASE_SECONDS * (2 ** (attempt - 1)), BACKOFF_MAX_SECONDS)


def _error_envelope(raw: bytes) -> tuple[str, str]:
    """Extract (code, message) from the standard error envelope. Never returns details."""
    try:
        envelope = json.loads(raw).get("error", {})
        return str(envelope.get("code", "http_error")), str(envelope.get("message", ""))
    except (ValueError, AttributeError):
        return "http_error", ""


class Api:
    """Minimal JSON client over urllib with retries on gateway errors and connection failures."""

    def __init__(self, base: str, token: str | None = None) -> None:
        self.base = base.rstrip("/")
        self.token = token

    def call(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        raw: bytes | None = None,
        content_type: str | None = None,
        root: bool = False,
    ) -> Any:
        """Send a request. Retries 502/503/504 and connection errors with exponential backoff.

        Retries can repeat a POST whose response was lost; every create step below first looks
        for an existing resource by name, so a repeat run stays idempotent.
        """
        url = self.base + ("" if root else API_PREFIX) + path
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = raw
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif raw is not None and content_type:
            headers["Content-Type"] = content_type

        for attempt in range(1, MAX_ATTEMPTS + 1):
            req = request.Request(url, data=data, method=method, headers=headers)
            try:
                with request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                    payload = response.read()
                try:
                    return json.loads(payload) if payload else None
                except ValueError:
                    raise ApiError(None, "invalid_json", f"{method} {path} returned non-JSON")
            except error.HTTPError as exc:
                code, message = _error_envelope(exc.read())
                if exc.code in RETRYABLE_STATUSES and attempt < MAX_ATTEMPTS:
                    time.sleep(_backoff(attempt))
                    continue
                raise ApiError(exc.code, code, f"{method} {path} failed: {message}") from None
            except (error.URLError, OSError) as exc:
                if attempt < MAX_ATTEMPTS:
                    time.sleep(_backoff(attempt))
                    continue
                reason = getattr(exc, "reason", exc.__class__.__name__)
                raise ApiError(None, "connection_failed", f"{method} {path}: {reason}") from None
        raise SeedError("unreachable retry state")  # pragma: no cover


def _items(data: Any) -> list[dict[str, Any]]:
    """Accept either ``{"items": [...]}`` (the usual envelope) or a bare list."""
    if isinstance(data, dict):
        data = data.get("items", [])
    return list(data) if isinstance(data, list) else []


def _find_by_name(items: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((item for item in items if item.get("name") == name), None)


def _wait(
    description: str,
    check: Any,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Poll ``check()`` until it returns a value or the deadline passes.

    ``check`` returns ``(done, value)``; transient gateway/connection errors keep polling.
    """
    deadline = time.monotonic() + timeout_seconds
    delay = POLL_START_SECONDS
    last_error: str | None = None
    while True:
        try:
            done, value = check()
            last_error = None
            if done:
                return value
        except ApiError as exc:
            if exc.status is not None and exc.status < 500:
                raise
            last_error = str(exc)
        if time.monotonic() >= deadline:
            suffix = f" Last error: {last_error}" if last_error else ""
            raise SeedError(f"Timed out waiting for {description}.{suffix}")
        time.sleep(delay)
        delay = min(delay * 1.5, POLL_MAX_SECONDS)


def ensure_account(api: Api, email: str, password: str) -> str:
    """Register, or log in when the account already exists. Returns a bearer token."""
    credentials = {"email": email, "password": password}
    try:
        data = api.call(
            "POST", "/auth/register", {**credentials, "display_name": DEMO_DISPLAY_NAME}
        )
        print("account: registered new demo user")
    except ApiError as exc:
        if exc.status != 409:
            raise
        try:
            data = api.call("POST", "/auth/login", credentials)
        except ApiError as login_exc:
            raise SeedError(
                "Demo account already exists but login failed; check RAGFORGE_DEMO_PASSWORD"
            ) from login_exc
        print("account: logged in to existing demo user")
    return str(data["access_token"])


def ensure_project(api: Api) -> str:
    projects = _items(api.call("GET", "/projects"))
    existing = _find_by_name(projects, PROJECT_NAME)
    if existing:
        print(f"project: reusing {existing['id']}")
        return str(existing["id"])
    created = api.call(
        "POST", "/projects", {"name": PROJECT_NAME, "description": PROJECT_DESCRIPTION}
    )
    print(f"project: created {created['id']}")
    return str(created["id"])


def ensure_personal_gemini_key(api: Api, value: str) -> None:
    """Create or rotate the user's default personal Gemini key. The value is never echoed."""
    path = "/me/llm-keys"
    existing = next(
        (
            k
            for k in _items(api.call("GET", path))
            if k.get("provider") == GEMINI_PROVIDER and k.get("label") == PERSONAL_KEY_LABEL
        ),
        None,
    )
    if existing:
        api.call("PATCH", f"{path}/{existing['id']}", {"api_key": value, "is_default": True})
        print(f"personal key: updated '{PERSONAL_KEY_LABEL}' (value not shown)")
        return
    api.call(
        "POST",
        path,
        {"provider": GEMINI_PROVIDER, "label": PERSONAL_KEY_LABEL, "api_key": value,
         "is_default": True},
    )
    print(f"personal key: created '{PERSONAL_KEY_LABEL}' (value not shown)")


def gemini_available(api: Api, project_id: str) -> tuple[bool, bool]:
    """(llm, embedding): whether Gemini is configured for this project (built-in or personal)."""
    try:
        providers = api.call("GET", f"/projects/{project_id}/providers")
    except ApiError:
        return False, False

    def configured(kind: str) -> bool:
        return any(
            p.get("id") == GEMINI_PROVIDER and p.get("configured")
            for p in providers.get(kind, [])
        )

    return configured("llm"), configured("embedding")


def ensure_flow_version(api: Api, project_id: str, flow: dict[str, Any]) -> None:
    """Deployments need a saved version; snapshot the draft if the flow has none."""
    current = api.call("GET", f"/projects/{project_id}/flows/{flow['id']}")
    if int(current.get("latest_version") or 0) > 0:
        return
    api.call(
        "POST", f"/projects/{project_id}/flows/{flow['id']}/versions", {"note": "Seeded demo"}
    )
    print(f"flow: saved version 1 of '{flow['name']}'")


def ensure_knowledge_base(api: Api, project_id: str, embedding_provider: str | None) -> str:
    path = f"/projects/{project_id}/knowledge-bases"
    existing = _find_by_name(_items(api.call("GET", path)), KB_NAME)
    if existing:
        print(f"knowledge base: reusing {existing['id']} ({existing['embedding_provider']})")
        return str(existing["id"])
    body: dict[str, Any] = {
        "name": KB_NAME,
        "description": "RAGForge handbook fixture used by the demo.",
    }
    if embedding_provider:
        body["embedding_provider"] = embedding_provider
    created = api.call("POST", path, body)
    print(f"knowledge base: created {created['id']} ({created['embedding_provider']})")
    return str(created["id"])


def _multipart(field: str, filename: str, data: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; '
        f'filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode()
    return head + data + tail, f"multipart/form-data; boundary={boundary}"


def ensure_indexed_document(api: Api, project_id: str, kb_id: str, timeout: float) -> None:
    """Upload the fixture unless an indexed copy exists, then wait for the worker to index it."""
    path = f"/projects/{project_id}/knowledge-bases/{kb_id}/documents"
    filename = FIXTURE_PATH.name

    def latest() -> dict[str, Any] | None:
        matches = [d for d in _items(api.call("GET", path)) if d.get("filename") == filename]
        return max(matches, key=lambda d: str(d.get("created_at", ""))) if matches else None

    current = latest()
    if current is None or current.get("status") == "failed":
        body, content_type = _multipart("file", filename, FIXTURE_PATH.read_bytes())
        current = api.call("POST", path, raw=body, content_type=content_type)
        print(f"document: uploaded {filename} ({current['id']})")
    else:
        print(f"document: found {filename} ({current['status']})")

    document_id = str(current["id"])

    def indexed() -> tuple[bool, dict[str, Any]]:
        doc = api.call("GET", f"{path}/{document_id}")
        if doc.get("status") == "failed":
            raise SeedError(f"Document indexing failed: {doc.get('error_message') or 'unknown'}")
        return doc.get("status") == "indexed", doc

    doc = _wait(f"document {filename} to be indexed", indexed, timeout)
    print(f"document: indexed with {doc.get('chunk_count')} chunks")


def ensure_flows_from_templates(
    api: Api, project_id: str, kb_id: str
) -> list[dict[str, Any]]:
    """Create one flow per template. Returns [{id, name, template_name, template_id}]."""
    try:
        templates = _items(api.call("GET", "/flow-templates"))
    except ApiError as exc:
        if exc.status == 404:
            print("WARNING: /flow-templates not available on this API; skipping flow templates")
            return []
        raise
    if not templates:
        print("WARNING: no flow templates returned; skipping flows")
        return []

    flows_path = f"/projects/{project_id}/flows"
    existing = _items(api.call("GET", flows_path))
    created: list[dict[str, Any]] = []
    for template in templates:
        name = f"Demo: {template.get('name', template.get('id'))}"
        flow = _find_by_name(existing, name)
        if flow is None:
            try:
                flow = api.call(
                    "POST",
                    f"{flows_path}/from-template",
                    {"template_id": template["id"], "name": name, "knowledge_base_id": kb_id},
                )
            except ApiError as exc:
                if exc.status == 404:
                    print(
                        "WARNING: POST flows/from-template returned 404; skipping flow templates"
                    )
                    return created
                raise
            print(f"flow: created '{name}' ({flow['id']})")
        else:
            print(f"flow: reusing '{name}' ({flow['id']})")
        created.append(
            {
                "id": str(flow["id"]),
                "name": name,
                "template_name": str(template.get("name", "")),
                "template_id": str(template["id"]),
            }
        )
    return created


def ensure_api_key_and_deployment(
    api: Api, base_url: str, project_id: str, flow: dict[str, Any]
) -> tuple[str | None, str | None]:
    """Create the deployment (and an API key if none exists). Returns (token_or_None, invoke_url)."""
    keys_path = f"/projects/{project_id}/api-keys"
    token: str | None = None
    try:
        keys = [k for k in _items(api.call("GET", keys_path)) if k.get("revoked_at") is None]
        if any(k.get("name") == API_KEY_NAME for k in keys):
            print("API key: reusing existing seed key (its token is not retrievable again)")
        else:
            created = api.call(
                "POST", keys_path, {"name": API_KEY_NAME, "scopes": API_KEY_SCOPES}
            )
            token = str(created["token"])
    except ApiError as exc:
        if exc.status != 404:
            raise
        print("WARNING: API keys endpoint not available; skipping API key")

    deployments_path = f"/projects/{project_id}/deployments"
    try:
        deployments = _items(api.call("GET", deployments_path))
        deployment = _find_by_name(deployments, DEPLOYMENT_NAME)
        if deployment is None:
            body: dict[str, Any] = {
                "flow_id": flow["id"],
                "name": DEPLOYMENT_NAME,
                "slug": DEPLOYMENT_SLUG,
            }
            try:
                deployment = api.call("POST", deployments_path, body)
            except ApiError as exc:
                if exc.status != 409:
                    raise
                # Slugs are globally unique; fall back to a generated slug.
                del body["slug"]
                deployment = api.call("POST", deployments_path, body)
            print(f"deployment: created '{DEPLOYMENT_NAME}' ({deployment['id']})")
        else:
            print(f"deployment: reusing '{DEPLOYMENT_NAME}' ({deployment['id']})")
        if deployment.get("status") != "active":
            deployment = api.call(
                "PATCH", f"{deployments_path}/{deployment['id']}", {"status": "active"}
            )
        invoke_url = str(deployment.get("invoke_url") or "")
    except ApiError as exc:
        if exc.status != 404:
            raise
        print("WARNING: deployments endpoint not available; skipping deployment")
        return token, None

    if invoke_url.startswith("/"):
        invoke_url = base_url.rstrip("/") + invoke_url
    return token, invoke_url


def ensure_sample_project(api: Api) -> str:
    """Create (or reuse) the sample project through the backend service. Returns its id."""
    try:
        project = api.call("POST", "/projects/sample")
    except ApiError as exc:
        if exc.status == 404:
            print("WARNING: POST /projects/sample not available on this API; skipping")
            return ""
        raise
    print(f"sample project: {project['id']} ({project['name']})")
    return str(project["id"])


def ask_playground(
    api: Api, project_id: str, kb_id: str, use_gemini: bool, timeout: float
) -> tuple[str, int]:
    """Ask the demo question. Returns (answer_text, citation_count)."""
    sessions_path = f"/projects/{project_id}/playground/sessions"
    session = api.call(
        "POST",
        sessions_path,
        {"title": PLAYGROUND_SESSION_TITLE, "knowledge_base_id": kb_id},
    )
    config: dict[str, Any] = {"llm_provider": GEMINI_PROVIDER} if use_gemini else {}
    asked = api.call(
        "POST",
        f"{sessions_path}/{session['id']}/messages",
        {"question": PLAYGROUND_QUESTION, "knowledge_base_id": kb_id, "config": config},
    )
    assistant_id = str(asked["assistant_message"]["id"])
    messages_path = f"{sessions_path}/{session['id']}/messages"

    def answered() -> tuple[bool, dict[str, Any]]:
        messages = _items(api.call("GET", messages_path))
        message = next((m for m in messages if str(m.get("id")) == assistant_id), None)
        if message is None:
            return False, {}
        if message.get("status") == "failed":
            raise SeedError("Playground answer failed; check the run in the Runs page")
        return message.get("status") == "complete", message

    message = _wait("the playground answer", answered, timeout)
    return str(message.get("content", "")), len(message.get("citations") or [])


def dry_run(api: Api) -> int:
    health = api.call("GET", "/health", root=True)
    print(f"health: {json.dumps(health)}")
    return 0


def run(args: argparse.Namespace) -> int:
    api = Api(args.api)
    if args.dry_run:
        return dry_run(api)

    email = os.environ.get("RAGFORGE_DEMO_EMAIL", "").strip()
    password = os.environ.get("RAGFORGE_DEMO_PASSWORD", "")
    if not email or not password:
        raise SeedError("Set RAGFORGE_DEMO_EMAIL and RAGFORGE_DEMO_PASSWORD in the environment")
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not args.sample_only and not FIXTURE_PATH.is_file():
        raise SeedError(f"Fixture not found: {FIXTURE_PATH}")

    api_health = api.call("GET", "/health", root=True)
    if api_health.get("status") != "ok":
        raise SeedError("API health check did not report ok")

    token = ensure_account(api, email, password)
    api.token = token
    sample_id = ensure_sample_project(api)
    if args.sample_only:
        print(f"frontend:        {FRONTEND_URL}")
        return 0 if sample_id else 1
    project_id = ensure_project(api)
    if gemini_key:
        ensure_personal_gemini_key(api, gemini_key)
    use_gemini, gemini_embeddings = gemini_available(api, project_id)
    print(f"gemini: llm={'yes' if use_gemini else 'no'} embeddings={'yes' if gemini_embeddings else 'no'}")
    kb_id = ensure_knowledge_base(
        api, project_id, GEMINI_PROVIDER if gemini_embeddings else None
    )
    ensure_indexed_document(api, project_id, kb_id, args.index_timeout)
    flows = ensure_flows_from_templates(api, project_id, kb_id)

    agentic = next((f for f in flows if "agentic" in f["template_name"].lower()), None)
    token_once: str | None = None
    invoke_url: str | None = None
    if agentic is None:
        print("WARNING: no 'Agentic RAG' flow template found; skipping API key and deployment")
    else:
        ensure_flow_version(api, project_id, agentic)
        token_once, invoke_url = ensure_api_key_and_deployment(
            api, args.api, project_id, agentic
        )

    answer, citations = ask_playground(api, project_id, kb_id, use_gemini, args.answer_timeout)

    print("")
    print("=== RAGForge demo seeded ===")
    print(f"project id:      {project_id}")
    print(f"knowledge base:  {kb_id}")
    for flow in flows:
        print(f"flow:            {flow['id']}  {flow['name']}")
    print(f"deployment URL:  {invoke_url or '(not created)'}")
    print(f"playground:      {answer.strip()[:300]}")
    print(f"citations:       {citations}")
    print(f"frontend:        {FRONTEND_URL}")
    if token_once:
        print("")
        print("WARNING: the API key below is shown ONCE. Store it now; it cannot be retrieved later.")
        print(f"API key token:   {token_once}")
        print("Claude Code:     claude mcp add --transport http ragforge "
              f"{args.api.rstrip('/')}{API_PREFIX}/mcp "
              f'--header "Authorization: Bearer {token_once}"')
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Seed a RAGForge demo project on a running API. Reads RAGFORGE_DEMO_EMAIL, "
            "RAGFORGE_DEMO_PASSWORD (required) and GEMINI_API_KEY (optional) from the environment."
        ),
    )
    parser.add_argument(
        "--api",
        default=DEFAULT_API,
        help=f"API base URL without /api/v1 (default: {DEFAULT_API})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="only check GET /health and exit",
    )
    parser.add_argument(
        "--sample-only",
        action="store_true",
        help="only log in and create (or reuse) the one-click sample project",
    )
    parser.add_argument(
        "--index-timeout",
        type=float,
        default=DEFAULT_INDEX_TIMEOUT_SECONDS,
        help="seconds to wait for document indexing (default: %(default)s)",
    )
    parser.add_argument(
        "--answer-timeout",
        type=float,
        default=DEFAULT_ANSWER_TIMEOUT_SECONDS,
        help="seconds to wait for the playground answer (default: %(default)s)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except SeedError as exc:
        # Messages never include the password or the Gemini key.
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
