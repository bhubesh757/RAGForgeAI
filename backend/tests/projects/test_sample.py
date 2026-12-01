"""One-click sample project and the getting-started checklist."""

from collections.abc import Iterator

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Job
from app.jobs.contract import JobKind
from app.projects.sample import SAMPLE_PROJECT_NAME, sample_documents, sample_rate_limiter
from tests.api.helpers import API, create_project
from tests.conftest import DrainJobs, RegisterUser

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _reset_sample_limiter() -> Iterator[None]:
    sample_rate_limiter.reset()
    yield
    sample_rate_limiter.reset()


ALL_FALSE = {
    "documents_indexed": False,
    "playground_asked": False,
    "flow_run": False,
    "evaluation_run": False,
    "deployment_created": False,
    "share_enabled": False,
}


def test_bundled_sample_content_is_small() -> None:
    files = sample_documents()
    assert len(files) == 6
    assert sum(path.stat().st_size for path in files) < 200_000


async def test_fresh_project_has_an_empty_checklist(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    pid = await create_project(client, auth_headers)
    overview = await client.get(f"{API}/projects/{pid}/overview", headers=auth_headers)
    assert overview.json()["onboarding"] == ALL_FALSE


async def test_sample_project_is_seeded_and_idempotent(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    drain_jobs: DrainJobs,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    created = await client.post(f"{API}/projects/sample", headers=auth_headers)
    assert created.status_code == 201, created.text
    project = created.json()
    assert project["name"] == SAMPLE_PROJECT_NAME
    pid = project["id"]

    again = await client.post(f"{API}/projects/sample", headers=auth_headers)
    assert again.status_code == 200
    assert again.json()["id"] == pid

    kbs = (await client.get(f"{API}/projects/{pid}/knowledge-bases", headers=auth_headers)).json()
    assert len(kbs["items"]) == 1
    assert kbs["items"][0]["embedding_provider"] == "local-hash"
    kb = kbs["items"][0]["id"]
    flows = (await client.get(f"{API}/projects/{pid}/flows", headers=auth_headers)).json()
    flow_items = flows["items"] if isinstance(flows, dict) else flows
    assert flow_items[0]["latest_version"] == 1
    deployments = (
        await client.get(f"{API}/projects/{pid}/deployments", headers=auth_headers)
    ).json()["items"]
    assert deployments[0]["status"] == "active"
    share = await client.get(
        f"{API}/projects/{pid}/deployments/{deployments[0]['id']}/share", headers=auth_headers
    )
    assert share.status_code == 200
    assert share.json()["enabled"] is False
    assert len(share.json()["starter_questions"]) == 3
    datasets = (
        await client.get(f"{API}/projects/{pid}/eval-datasets", headers=auth_headers)
    ).json()
    assert datasets["items"][0]["case_count"] == 8

    # The eval job waits ~20 s so ingestion runs first.
    async with session_factory() as session:
        jobs = list(await session.scalars(select(Job)))
    eval_jobs = [j for j in jobs if j.kind == JobKind.RUN_EVALUATION.value]
    ingest_jobs = [j for j in jobs if j.kind == JobKind.INGEST_DOCUMENT.value]
    assert len(eval_jobs) == 1
    assert len(ingest_jobs) == 6
    assert all(eval_jobs[0].run_after > j.run_after for j in ingest_jobs)

    await drain_jobs()  # ingests the documents (the eval job is not yet due)
    docs = (
        await client.get(
            f"{API}/projects/{pid}/knowledge-bases/{kb}/documents", headers=auth_headers
        )
    ).json()["items"]
    assert len(docs) == 6
    assert all(d["status"] == "indexed" for d in docs)

    overview = (await client.get(f"{API}/projects/{pid}/overview", headers=auth_headers)).json()
    assert overview["onboarding"] == {
        **ALL_FALSE,
        "documents_indexed": True,
        "evaluation_run": True,
        "deployment_created": True,
    }

    enabled = await client.put(
        f"{API}/projects/{pid}/deployments/{deployments[0]['id']}/share",
        json={"enabled": True},
        headers=auth_headers,
    )
    public_id = enabled.json()["public_id"]
    reply = await client.post(
        f"{API}/public/chat/{public_id}/messages", json={"message": "What is a code pipeline?"}
    )
    assert reply.status_code == 200
    assert reply.json()["status"] == "succeeded"
    assert reply.json()["citations"][0]["title"] == "04-code-pipelines.md"
    overview = (await client.get(f"{API}/projects/{pid}/overview", headers=auth_headers)).json()
    assert overview["onboarding"]["share_enabled"] is True


async def test_sample_project_rate_limit_and_isolation(
    client: httpx.AsyncClient, register_user: RegisterUser
) -> None:
    alice = await register_user(email="alice-sample@example.com")
    bob = await register_user(email="bob-sample@example.com")
    for _ in range(3):
        created = await client.post(f"{API}/projects/sample", headers=alice)
        assert created.status_code == 201
        await client.delete(f"{API}/projects/{created.json()['id']}", headers=alice)
    limited = await client.post(f"{API}/projects/sample", headers=alice)
    assert limited.status_code == 429
    # Another organization gets its own sample project.
    other = await client.post(f"{API}/projects/sample", headers=bob)
    assert other.status_code == 201
    listing = (await client.get(f"{API}/projects", headers=alice)).json()["items"]
    assert other.json()["id"] not in {p["id"] for p in listing}
