"""Evaluation datasets, cases and run endpoints (validation, conflicts, tenant isolation)."""

import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Flow, FlowVersion
from tests.api.helpers import API, create_project
from tests.conftest import RegisterUser
from tests.evaluations.helpers import create_dataset, datasets_url, runs_url
from tests.knowledge_bases.helpers import create_kb

pytestmark = pytest.mark.integration


async def test_requires_authentication(client: httpx.AsyncClient) -> None:
    pid = uuid.uuid4()
    assert (await client.get(f"{API}/projects/{pid}/eval-datasets")).status_code == 401
    assert (await client.get(f"{API}/projects/{pid}/eval-runs")).status_code == 401


async def test_dataset_crud_and_conflicts(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    base = datasets_url(pid)
    created = await client.post(
        base, json={"name": " Golden set ", "description": "d"}, headers=auth_headers
    )
    assert created.status_code == 201, created.text
    dataset = created.json()
    assert dataset["name"] == "Golden set"
    assert dataset["case_count"] == 0
    assert set(dataset) == {
        "id",
        "project_id",
        "name",
        "description",
        "case_count",
        "created_at",
        "updated_at",
    }

    duplicate = await client.post(base, json={"name": "Golden set"}, headers=auth_headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"
    assert (await client.post(base, json={"name": "  "}, headers=auth_headers)).status_code == 422
    assert (
        await client.post(base, json={"name": "x", "extra": 1}, headers=auth_headers)
    ).status_code == 422

    other = (await client.post(base, json={"name": "Other"}, headers=auth_headers)).json()
    one = f"{base}/{dataset['id']}"
    clash = await client.patch(
        f"{base}/{other['id']}", json={"name": "Golden set"}, headers=auth_headers
    )
    assert clash.status_code == 409
    patched = await client.patch(one, json={"description": "new"}, headers=auth_headers)
    assert patched.status_code == 200
    assert patched.json()["description"] == "new"
    assert patched.json()["name"] == "Golden set"

    listing = (await client.get(base, headers=auth_headers)).json()["items"]
    assert {d["name"] for d in listing} == {"Golden set", "Other"}

    assert (await client.delete(one, headers=auth_headers)).status_code == 204
    assert (await client.get(one, headers=auth_headers)).status_code == 404
    assert (await client.get(f"{base}/{uuid.uuid4()}", headers=auth_headers)).status_code == 404


async def test_case_crud_import_export(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    dataset = await create_dataset(client, auth_headers, pid)
    base = f"{datasets_url(pid)}/{dataset['id']}"

    created = await client.post(
        f"{base}/cases",
        json={
            "question": "  How long is the refund window? ",
            "expected_answer": "30 days",
            "expected_sources": ["policies.txt", "Policies.TXT", " ", "faq.md"],
            "metadata": {"tag": "refunds"},
        },
        headers=auth_headers,
    )
    assert created.status_code == 201, created.text
    case = created.json()
    assert case["question"] == "How long is the refund window?"
    assert case["expected_sources"] == ["policies.txt", "faq.md"]
    assert case["position"] == 0
    assert case["metadata"] == {"tag": "refunds"}
    assert set(case) == {
        "id",
        "dataset_id",
        "position",
        "question",
        "expected_answer",
        "expected_sources",
        "metadata",
    }

    second = (
        await client.post(
            f"{base}/cases",
            json={"question": "Second", "expected_answer": ""},
            headers=auth_headers,
        )
    ).json()
    assert second["expected_answer"] is None
    assert second["position"] == 1

    patched = await client.patch(
        f"{base}/cases/{case['id']}",
        json={"expected_answer": None, "expected_sources": ["a.txt"]},
        headers=auth_headers,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["expected_answer"] is None
    assert patched.json()["expected_sources"] == ["a.txt"]
    assert patched.json()["question"] == "How long is the refund window?"

    assert (
        await client.delete(f"{base}/cases/{second['id']}", headers=auth_headers)
    ).status_code == 204
    assert (
        await client.patch(
            f"{base}/cases/{second['id']}", json={"question": "x"}, headers=auth_headers
        )
    ).status_code == 404

    imported = await client.post(
        f"{base}/import",
        json={
            "cases": [
                {"question": "Q1", "expected_sources": ["x.txt"]},
                {"question": "Q2", "expected_answer": "A2", "metadata": {"k": 1}},
            ]
        },
        headers=auth_headers,
    )
    assert imported.status_code == 200, imported.text
    assert imported.json() == {"imported": 2}
    cases = (await client.get(f"{base}/cases", headers=auth_headers)).json()["items"]
    assert [c["question"] for c in cases] == ["How long is the refund window?", "Q1", "Q2"]
    assert (await client.get(base, headers=auth_headers)).json()["case_count"] == 3

    exported = await client.get(f"{base}/export", headers=auth_headers)
    assert exported.status_code == 200
    document = exported.json()
    assert document["name"] == dataset["name"]
    assert document["cases"][2] == {
        "question": "Q2",
        "expected_answer": "A2",
        "expected_sources": [],
        "metadata": {"k": 1},
    }

    # Round trip: replace with the export.
    replaced = await client.post(
        f"{base}/import",
        json={"cases": document["cases"][:1], "replace": True},
        headers=auth_headers,
    )
    assert replaced.json() == {"imported": 1}
    cases = (await client.get(f"{base}/cases", headers=auth_headers)).json()["items"]
    assert [c["question"] for c in cases] == ["How long is the refund window?"]


async def test_case_validation(client: httpx.AsyncClient, auth_headers: dict[str, str]) -> None:
    pid = await create_project(client, auth_headers)
    dataset = await create_dataset(client, auth_headers, pid)
    base = f"{datasets_url(pid)}/{dataset['id']}"
    bad_cases = [
        {"question": ""},
        {"question": "   "},
        {"question": "x" * 4001},
        {"question": "q", "expected_sources": "a.txt"},
        {"question": "q", "expected_sources": ["x" * 501]},
        {"question": "q", "unknown": 1},
        {"question": "q", "metadata": {"blob": "x" * 20_000}},
    ]
    for body in bad_cases:
        response = await client.post(f"{base}/cases", json=body, headers=auth_headers)
        assert response.status_code == 422, body
    too_many = await client.post(
        f"{base}/import", json={"cases": [{"question": "q"}] * 501}, headers=auth_headers
    )
    assert too_many.status_code == 422
    exactly = await client.post(
        f"{base}/import", json={"cases": [{"question": "q"}] * 500}, headers=auth_headers
    )
    assert exactly.json() == {"imported": 500}
    invalid_item = await client.post(
        f"{base}/import",
        json={"cases": [{"question": "ok"}, {"question": ""}]},
        headers=auth_headers,
    )
    assert invalid_item.status_code == 422
    assert (await client.get(base, headers=auth_headers)).json()["case_count"] == 500


async def test_run_creation_validation(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    pid = await create_project(client, auth_headers)
    kb = await create_kb(client, auth_headers, pid)
    empty = await create_dataset(client, auth_headers, pid, name="Empty")
    full = await create_dataset(client, auth_headers, pid, cases=[{"question": "q"}], name="Full")
    url = runs_url(pid)
    pipeline = {"kind": "pipeline", "spec": {}, "knowledge_base_id": kb["id"]}

    no_cases = await client.post(
        url, json={"dataset_id": empty["id"], "target": pipeline}, headers=auth_headers
    )
    assert no_cases.status_code == 422
    missing_dataset = await client.post(
        url, json={"dataset_id": str(uuid.uuid4()), "target": pipeline}, headers=auth_headers
    )
    assert missing_dataset.status_code == 404
    both = await client.post(
        url,
        json={
            "dataset_id": full["id"],
            "target": {**pipeline, "pipeline_id": str(uuid.uuid4())},
        },
        headers=auth_headers,
    )
    assert both.status_code == 422
    no_kb = await client.post(
        url,
        json={"dataset_id": full["id"], "target": {"kind": "pipeline", "spec": {}}},
        headers=auth_headers,
    )
    assert no_kb.status_code == 422
    bad_kind = await client.post(
        url, json={"dataset_id": full["id"], "target": {"kind": "nope"}}, headers=auth_headers
    )
    assert bad_kind.status_code == 422
    bad_top_k = await client.post(
        url,
        json={"dataset_id": full["id"], "target": pipeline, "config": {"top_k": 0}},
        headers=auth_headers,
    )
    assert bad_top_k.status_code == 422
    missing_flow = await client.post(
        url,
        json={"dataset_id": full["id"], "target": {"kind": "flow", "flow_id": str(uuid.uuid4())}},
        headers=auth_headers,
    )
    assert missing_flow.status_code == 404

    # A flow without a saved version, then one without an Input node.
    flows = f"{API}/projects/{pid}/flows"
    flow = (await client.post(flows, json={"name": "Draft"}, headers=auth_headers)).json()
    unsaved = await client.post(
        url,
        json={"dataset_id": full["id"], "target": {"kind": "flow", "flow_id": flow["id"]}},
        headers=auth_headers,
    )
    assert unsaved.status_code == 422
    # A saved version without an Input node (inserted directly; such graphs may not validate).
    no_input = (await client.post(flows, json={"name": "No input"}, headers=auth_headers)).json()
    async with session_factory() as session, session.begin():
        flow_row = await session.get(Flow, uuid.UUID(no_input["id"]))
        assert flow_row is not None
        flow_row.latest_version = 1
        session.add(
            FlowVersion(
                flow_id=flow_row.id,
                version=1,
                graph={"nodes": [{"id": "t", "type": "core.output", "config": {}}], "edges": []},
            )
        )
    response = await client.post(
        url,
        json={"dataset_id": full["id"], "target": {"kind": "flow", "flow_id": no_input["id"]}},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert "Input" in response.json()["error"]["message"]
    missing_version = await client.post(
        url,
        json={
            "dataset_id": full["id"],
            "target": {"kind": "flow", "flow_id": no_input["id"], "version": 7},
        },
        headers=auth_headers,
    )
    assert missing_version.status_code == 404

    ok = await client.post(
        url,
        json={"dataset_id": full["id"], "target": pipeline, "config": {"top_k": 3}},
        headers=auth_headers,
    )
    assert ok.status_code == 202, ok.text
    run = ok.json()
    assert run["status"] == "queued"
    assert run["total"] == 1
    assert run["completed"] == 0
    assert run["config"] == {"top_k": 3, "judge": False}
    assert run["evaluator_version"] == "v1"
    assert run["dataset_name"] == "Full"
    assert run["target"]["kind"] == "pipeline"
    assert run["target"]["knowledge_base_id"] == kb["id"]
    assert run["target_label"] == "Custom pipeline · kb"
    assert run["summary"] is None
    assert run["rerun_of"] is None

    # Dataset deletion is refused while a run is active; cancelling a queued run is immediate.
    delete = await client.delete(f"{datasets_url(pid)}/{full['id']}", headers=auth_headers)
    assert delete.status_code == 409
    rerun = await client.post(f"{url}/{run['id']}/rerun-failed", headers=auth_headers)
    assert rerun.status_code == 409
    cancelled = await client.post(f"{url}/{run['id']}/cancel", headers=auth_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["error"]["code"] == "cancelled"
    again = await client.post(f"{url}/{run['id']}/cancel", headers=auth_headers)
    assert again.json()["status"] == "cancelled"
    nothing_failed = await client.post(f"{url}/{run['id']}/rerun-failed", headers=auth_headers)
    assert nothing_failed.status_code == 409

    listing = (await client.get(url, headers=auth_headers)).json()["items"]
    assert [r["id"] for r in listing] == [run["id"]]
    filtered = await client.get(url, params={"dataset_id": empty["id"]}, headers=auth_headers)
    assert filtered.json()["items"] == []
    assert (await client.get(f"{url}/{run['id']}/results", headers=auth_headers)).json() == {
        "items": []
    }
    assert (
        await client.delete(f"{datasets_url(pid)}/{full['id']}", headers=auth_headers)
    ).status_code == 204
    assert (await client.get(f"{url}/{run['id']}", headers=auth_headers)).status_code == 404


async def test_tenant_isolation(client: httpx.AsyncClient, register_user: RegisterUser) -> None:
    alice = await register_user(email="alice-eval@example.com")
    bob = await register_user(email="bob-eval@example.com")
    pid = await create_project(client, alice)
    other_pid = await create_project(client, alice, name="Other")
    kb = await create_kb(client, alice, pid)
    foreign_kb = await create_kb(client, alice, other_pid)
    dataset = await create_dataset(client, alice, pid, cases=[{"question": "q"}])
    base = f"{datasets_url(pid)}/{dataset['id']}"
    case_id = (await client.get(f"{base}/cases", headers=alice)).json()["items"][0]["id"]
    run = (
        await client.post(
            runs_url(pid),
            json={
                "dataset_id": dataset["id"],
                "target": {"kind": "pipeline", "spec": {}, "knowledge_base_id": kb["id"]},
            },
            headers=alice,
        )
    ).json()

    # Bob sees nothing of Alice's project.
    for method, url in [
        ("GET", datasets_url(pid)),
        ("GET", base),
        ("PATCH", base),
        ("DELETE", base),
        ("GET", f"{base}/cases"),
        ("DELETE", f"{base}/cases/{case_id}"),
        ("GET", f"{base}/export"),
        ("GET", runs_url(pid)),
        ("GET", f"{runs_url(pid)}/{run['id']}"),
        ("GET", f"{runs_url(pid)}/{run['id']}/results"),
        ("POST", f"{runs_url(pid)}/{run['id']}/cancel"),
        ("POST", f"{runs_url(pid)}/{run['id']}/rerun-failed"),
    ]:
        kwargs = {"json": {"name": "z"}} if method == "PATCH" else {}
        response = await client.request(method, url, headers=bob, **kwargs)
        assert response.status_code == 404, (method, url, response.status_code)
    stolen = await client.post(f"{base}/import", json={"cases": [{"question": "q"}]}, headers=bob)
    assert stolen.status_code == 404

    # Resources of one project are not reachable through another project's URLs.
    assert (
        await client.get(f"{datasets_url(other_pid)}/{dataset['id']}", headers=alice)
    ).status_code == 404
    assert (
        await client.get(f"{runs_url(other_pid)}/{run['id']}", headers=alice)
    ).status_code == 404
    cross_dataset = await client.post(
        runs_url(other_pid),
        json={
            "dataset_id": dataset["id"],
            "target": {"kind": "pipeline", "spec": {}, "knowledge_base_id": foreign_kb["id"]},
        },
        headers=alice,
    )
    assert cross_dataset.status_code == 404
    cross_kb = await client.post(
        runs_url(pid),
        json={
            "dataset_id": dataset["id"],
            "target": {"kind": "pipeline", "spec": {}, "knowledge_base_id": foreign_kb["id"]},
        },
        headers=alice,
    )
    assert cross_kb.status_code == 404
