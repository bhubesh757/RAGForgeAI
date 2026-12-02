"""TEST-ONLY helpers: a RAG deployment over a small handbook, and share URLs."""

from dataclasses import dataclass
from typing import Any

import httpx

from tests.api.helpers import API, create_project
from tests.api_keys.helpers import create_deployment
from tests.conftest import DrainJobs
from tests.knowledge_bases.helpers import create_kb, upload_ok

HANDBOOK = b"""# Pelican Handbook

Pelicans nest on the quiet northern cliffs of Gull Island every spring.

## Feeding

Pelicans scoop fish with their throat pouch and drain the water before swallowing.

## Code pipelines

A code pipeline is a LangGraph graph of retrieval steps, edited in Pipeline Studio.
"""


@dataclass(frozen=True)
class ChatSetup:
    """A project with an indexed KB, a RAG Q&A flow (v1) and an active deployment."""

    project_id: str
    kb_id: str
    flow_id: str
    deployment: dict[str, Any]

    @property
    def share_url(self) -> str:
        """Owner share settings URL."""
        return f"{API}/projects/{self.project_id}/deployments/{self.deployment['id']}/share"

    @property
    def conversations_url(self) -> str:
        """Owner conversations URL."""
        return f"{API}/projects/{self.project_id}/deployments/{self.deployment['id']}/conversations"


def public_url(public_id: str) -> str:
    """Public chat base URL."""
    return f"{API}/public/chat/{public_id}"


async def rag_deployment(
    client: httpx.AsyncClient, headers: dict[str, str], drain_jobs: DrainJobs, name: str = "Bot"
) -> ChatSetup:
    """Build the RAG deployment used by the chat tests (local demo providers)."""
    pid = await create_project(client, headers)
    kb = await create_kb(client, headers, pid, embedding_provider="local-hash")
    await upload_ok(client, headers, pid, kb["id"], "handbook.md", HANDBOOK)
    await drain_jobs()
    flow = await client.post(
        f"{API}/projects/{pid}/flows/from-template",
        json={"template_id": "rag-qa", "name": "QA", "knowledge_base_id": kb["id"]},
        headers=headers,
    )
    assert flow.status_code == 201, flow.text
    deployment = await create_deployment(client, headers, pid, flow.json()["id"], name=name)
    return ChatSetup(pid, kb["id"], flow.json()["id"], deployment)


async def enable_share(
    client: httpx.AsyncClient, headers: dict[str, str], setup: ChatSetup, **body: Any
) -> dict[str, Any]:
    """Create/enable the share and return ShareOut."""
    response = await client.put(setup.share_url, json={"enabled": True, **body}, headers=headers)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result
