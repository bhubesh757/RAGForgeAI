"""TEST-ONLY API helpers."""

import itertools
from typing import Any

import httpx

API = "/api/v1"


async def create_project(
    client: httpx.AsyncClient, headers: dict[str, str], name: str = "Demo"
) -> str:
    """Create a project via the API and return its id."""
    response = await client.post(f"{API}/projects", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    project_id: str = response.json()["id"]
    return project_id


def linear_graph_json(middle: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """JSON for ``in -> middle... -> out`` connected through text ports."""
    nodes: list[dict[str, Any]] = [{"id": "in", "type": "core.input", "config": {"name": "q"}}]
    nodes += middle or []
    nodes.append({"id": "out", "type": "core.output", "config": {}})
    ids = [n["id"] for n in nodes]
    edges = []
    for source, target in itertools.pairwise(ids):
        edges.append(
            {
                "id": f"{source}-{target}",
                "source": source,
                "source_port": "text",
                "target": target,
                "target_port": "value" if target == "out" else "text",
            }
        )
    return {"nodes": nodes, "edges": edges}
