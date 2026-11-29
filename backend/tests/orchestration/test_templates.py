"""Flow templates: gallery, create-from-template, validation, and an end-to-end agent run."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.flows.templates.definitions import FLOW_TEMPLATES
from app.flows.validation import has_errors, validate_graph
from app.nodes.contract import ValidationContext, ValidationSeverity
from app.nodes.registry import get_node_registry
from tests.conftest import DrainJobs
from tests.knowledge_bases.helpers import API, create_kb, create_project, upload_ok

pytestmark = pytest.mark.integration

TEXT = (
    "Our office is open Monday to Friday from nine to five.\n\n"
    "Refunds are processed within five business days after approval.\n\n"
    "Password resets are done from the login page."
)
REQUIRED_TEMPLATES = {"rag-qa", "agentic-rag", "support-triage-router", "research-agent-mcp"}


async def _indexed_kb(
    client: httpx.AsyncClient, headers: dict[str, str], drain_jobs: DrainJobs
) -> tuple[str, str]:
    project_id = await create_project(client, headers)
    kb = await create_kb(client, headers, project_id, chunk_size=100, chunk_overlap=0)
    await upload_ok(client, headers, project_id, kb["id"], "office.txt", TEXT.encode())
    await drain_jobs()
    return project_id, str(kb["id"])


async def _from_template(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, **body: Any
) -> httpx.Response:
    return await client.post(
        f"{API}/projects/{project_id}/flows/from-template", json=body, headers=headers
    )


async def _run(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    drain_jobs: DrainJobs,
    project_id: str,
    flow_id: str,
    inputs: dict[str, str],
) -> dict[str, Any]:
    started = await client.post(
        f"{API}/projects/{project_id}/flows/{flow_id}/runs",
        json={"inputs": inputs},
        headers=headers,
    )
    assert started.status_code == 202, started.text
    await drain_jobs()
    detail = await client.get(
        f"{API}/projects/{project_id}/runs/{started.json()['id']}", headers=headers
    )
    assert detail.status_code == 200
    result: dict[str, Any] = detail.json()
    return result


async def test_list_templates(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await client.get(f"{API}/flow-templates", headers=auth_headers)
    assert response.status_code == 200
    items = response.json()
    assert {item["id"] for item in items} >= REQUIRED_TEMPLATES
    for item in items:
        assert set(item) == {"id", "name", "description", "tags", "node_count"}
        assert item["node_count"] > 0
    assert (await client.get(f"{API}/flow-templates")).status_code == 401


async def test_every_template_validates_against_the_real_validator(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    project_id = uuid.UUID(await create_project(client, auth_headers))
    kb = await create_kb(client, auth_headers, str(project_id))
    async with session_factory() as session:
        context = ValidationContext(project_id=project_id, session=session, settings=settings)
        for template in FLOW_TEMPLATES:
            issues = await validate_graph(
                template.build(uuid.UUID(kb["id"])),
                registry=get_node_registry(),
                settings=settings,
                context=context,
            )
            assert not has_errors(issues), (template.id, issues)
            assert [i for i in issues if i.severity is ValidationSeverity.WARNING] == [], (
                template.id,
                issues,
            )


async def test_create_from_template_and_errors(
    client: httpx.AsyncClient, auth_headers: dict[str, str], register_user: Any
) -> None:
    project_id = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, project_id)
    created = await _from_template(
        client, auth_headers, project_id, template_id="agentic-rag", knowledge_base_id=kb["id"]
    )
    assert created.status_code == 201, created.text
    flow = created.json()
    assert flow["name"] == "Agentic RAG (tool-using agent)"
    agent = next(n for n in flow["graph"]["nodes"] if n["type"] == "orchestration.agent")
    assert agent["config"]["knowledge_base_ids"] == [kb["id"]]
    # A valid template is saved as version 1 so it can be deployed immediately.
    assert flow["latest_version"] == 1

    named = await _from_template(
        client, auth_headers, project_id, template_id="research-agent-mcp", name="Mine"
    )
    assert named.status_code == 201
    assert named.json()["name"] == "Mine"
    listed = await client.get(f"{API}/projects/{project_id}/flows", headers=auth_headers)
    assert len(listed.json()["items"]) == 2

    unknown = await _from_template(client, auth_headers, project_id, template_id="nope")
    assert unknown.status_code == 404
    foreign_kb = await _from_template(
        client,
        auth_headers,
        project_id,
        template_id="rag-qa",
        knowledge_base_id=str(uuid.uuid4()),
    )
    assert foreign_kb.status_code == 404
    other_user = await register_user(email="bob@example.com")
    forbidden = await _from_template(client, other_user, project_id, template_id="rag-qa")
    assert forbidden.status_code in (403, 404)
    extra = await _from_template(client, auth_headers, project_id, template_id="rag-qa", x=1)
    assert extra.status_code == 422


async def test_agentic_rag_template_runs_end_to_end(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    project_id, kb_id = await _indexed_kb(client, auth_headers, drain_jobs)
    created = await _from_template(
        client, auth_headers, project_id, template_id="agentic-rag", knowledge_base_id=kb_id
    )
    flow = created.json()
    run = await _run(
        client,
        auth_headers,
        drain_jobs,
        project_id,
        flow["id"],
        {"question": "How long do refunds take?"},
    )
    assert run["status"] == "succeeded", run
    answer = run["outputs"]["answer"]
    assert answer["provider"] == "local-extractive"
    assert "[1]" in answer["text"]
    assert answer["citations"]
    assert answer["citations"][0]["document_name"] == "office.txt"
    steps = answer["metadata"]["steps"]
    assert [s["type"] for s in steps] == ["tool_call", "answer"]
    assert steps[0]["tool"] == "knowledge_base_search"
    assert not steps[0]["is_error"]
    agent_trace = next(n for n in run["node_runs"] if n["node_id"] == "agent")
    assert any("knowledge_base_search" in line["message"] for line in agent_trace["logs"])


async def test_support_triage_template_runs_only_the_chosen_branch(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs: DrainJobs
) -> None:
    project_id, kb_id = await _indexed_kb(client, auth_headers, drain_jobs)
    created = await _from_template(
        client,
        auth_headers,
        project_id,
        template_id="support-triage-router",
        knowledge_base_id=kb_id,
    )
    run = await _run(
        client,
        auth_headers,
        drain_jobs,
        project_id,
        created.json()["id"],
        {"ticket": "I want a refund for a duplicate payment"},
    )
    assert run["status"] == "succeeded", run
    statuses = {n["node_id"]: n["status"] for n in run["node_runs"]}
    assert statuses["billing_agent"] == "succeeded"
    assert {statuses[n] for n in ("technical_agent", "account_agent", "general_agent")} == {
        "skipped"
    }
    assert statuses["merge"] == "succeeded"
    assert "[1]" in run["outputs"]["reply"]
