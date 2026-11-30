"""TEST-ONLY helpers for evaluation tests."""

from typing import Any

import httpx

from tests.api.helpers import API, create_project
from tests.conftest import DrainJobs
from tests.knowledge_bases.helpers import create_kb, upload_ok

POLICIES = (
    "Refund policy: customers can request a refund within 30 days of purchase.\n\n"
    "Shipping policy: orders ship within two business days to most regions.\n\n"
    "Warranty: hardware is covered for one year against manufacturing defects."
)
CATALOG = (
    "Catalog entry: pump model KV-4471 ships with a ceramic seal and a two year guarantee.\n\n"
    "Catalog entry: pump model KV-9902 ships with a steel seal and a one year guarantee."
)


def datasets_url(project_id: str) -> str:
    """Datasets collection URL."""
    return f"{API}/projects/{project_id}/eval-datasets"


def runs_url(project_id: str) -> str:
    """Evaluation runs collection URL."""
    return f"{API}/projects/{project_id}/eval-runs"


async def make_kb(
    client: httpx.AsyncClient, headers: dict[str, str], drain_jobs: DrainJobs
) -> tuple[str, str]:
    """A project with an ingested two-document knowledge base."""
    pid = await create_project(client, headers)
    kb = await create_kb(client, headers, pid, chunk_size=120, chunk_overlap=20)
    await upload_ok(client, headers, pid, kb["id"], "policies.txt", POLICIES.encode())
    await upload_ok(client, headers, pid, kb["id"], "catalog.txt", CATALOG.encode())
    await drain_jobs()
    return pid, str(kb["id"])


async def create_dataset(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    project_id: str,
    cases: list[dict[str, Any]] | None = None,
    name: str = "Support questions",
) -> dict[str, Any]:
    """Create a dataset and (optionally) import cases into it."""
    response = await client.post(datasets_url(project_id), json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    dataset: dict[str, Any] = response.json()
    if cases:
        imported = await client.post(
            f"{datasets_url(project_id)}/{dataset['id']}/import",
            json={"cases": cases},
            headers=headers,
        )
        assert imported.status_code == 200, imported.text
    return dataset


async def start_run(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """POST an evaluation run and assert it was queued."""
    response = await client.post(runs_url(project_id), json=body, headers=headers)
    assert response.status_code == 202, response.text
    run: dict[str, Any] = response.json()
    assert run["status"] == "queued"
    return run


async def get_run(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, run_id: str
) -> dict[str, Any]:
    """GET one evaluation run."""
    response = await client.get(f"{runs_url(project_id)}/{run_id}", headers=headers)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


async def get_results(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, run_id: str
) -> list[dict[str, Any]]:
    """GET the per-case results of a run."""
    response = await client.get(f"{runs_url(project_id)}/{run_id}/results", headers=headers)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items
