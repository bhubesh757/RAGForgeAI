"""Run history, events, cancellation and SSE streaming."""

import json
import uuid

import httpx
import pytest

from tests.api.helpers import API, create_project, linear_graph_json

pytestmark = pytest.mark.integration


async def _queued_run(client: httpx.AsyncClient, headers: dict[str, str]) -> tuple[str, str, str]:
    pid = await create_project(client, headers)
    flow = await client.post(
        f"{API}/projects/{pid}/flows",
        json={"name": "F", "graph": linear_graph_json()},
        headers=headers,
    )
    fid = flow.json()["id"]
    run = await client.post(
        f"{API}/projects/{pid}/flows/{fid}/runs", json={"inputs": {"in": "x"}}, headers=headers
    )
    assert run.status_code == 202, run.text
    return pid, fid, run.json()["id"]


def _parse_sse(body: str) -> list[dict[str, str]]:
    messages = []
    for block in body.replace("\r\n", "\n").split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.split("\n"):
            if line and not line.startswith(":") and ":" in line:
                key, value = line.split(":", 1)
                fields[key] = value.strip()
        if "data" in fields:
            messages.append(fields)
    return messages


async def test_list_detail_and_events(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs
) -> None:
    pid, fid, rid = await _queued_run(client, auth_headers)
    await drain_jobs()
    runs = (await client.get(f"{API}/projects/{pid}/runs", headers=auth_headers)).json()["items"]
    assert [r["id"] for r in runs] == [rid]
    assert (
        await client.get(f"{API}/projects/{pid}/runs?flow_id={uuid.uuid4()}", headers=auth_headers)
    ).json()["items"] == []
    assert (
        len(
            (
                await client.get(
                    f"{API}/projects/{pid}/runs?flow_id={fid}&source=flow", headers=auth_headers
                )
            ).json()["items"]
        )
        == 1
    )
    assert (
        await client.get(f"{API}/projects/{pid}/runs?source=playground", headers=auth_headers)
    ).json()["items"] == []

    detail = (await client.get(f"{API}/projects/{pid}/runs/{rid}", headers=auth_headers)).json()
    assert detail["status"] == "succeeded"
    assert detail["graph_snapshot"]["nodes"][0]["id"] == "in"
    assert {n["node_id"]: n["status"] for n in detail["node_runs"]} == {
        "in": "succeeded",
        "out": "succeeded",
    }
    assert set(detail["metrics"]) == {
        "duration_ms",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "cost_usd",
    }

    events = (
        await client.get(f"{API}/projects/{pid}/runs/{rid}/events", headers=auth_headers)
    ).json()["items"]
    assert [e["sequence"] for e in events] == list(range(1, len(events) + 1))
    assert events[0]["type"] == "run.queued"
    assert events[-1]["type"] == "run.succeeded"
    tail = (
        await client.get(f"{API}/projects/{pid}/runs/{rid}/events?after=3", headers=auth_headers)
    ).json()["items"]
    assert [e["sequence"] for e in tail] == list(range(4, len(events) + 1))


async def test_sse_stream_resumes_and_terminates(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs
) -> None:
    pid, _, rid = await _queued_run(client, auth_headers)
    await drain_jobs()
    full = await client.get(f"{API}/projects/{pid}/runs/{rid}/stream", headers=auth_headers)
    assert full.status_code == 200
    assert full.headers["content-type"].startswith("text/event-stream")
    messages = _parse_sse(full.text)
    assert [int(m["id"]) for m in messages] == list(range(1, len(messages) + 1))
    assert messages[-1]["event"] == "run.succeeded"
    assert json.loads(messages[0]["data"])["type"] == "run.queued"

    resumed = await client.get(
        f"{API}/projects/{pid}/runs/{rid}/stream?after=3", headers=auth_headers
    )
    assert [int(m["id"]) for m in _parse_sse(resumed.text)] == list(range(4, len(messages) + 1))
    by_header = await client.get(
        f"{API}/projects/{pid}/runs/{rid}/stream?after=1",
        headers={**auth_headers, "Last-Event-ID": str(len(messages) - 1)},
    )
    assert [m["event"] for m in _parse_sse(by_header.text)] == ["run.succeeded"]

    token = auth_headers["Authorization"].split()[1]
    via_query = await client.get(
        f"{API}/projects/{pid}/runs/{rid}/stream?access_token={token}&after={len(messages) - 1}"
    )
    assert via_query.status_code == 200
    assert [m["event"] for m in _parse_sse(via_query.text)] == ["run.succeeded"]


async def test_cancel_queued_run(
    client: httpx.AsyncClient, auth_headers: dict[str, str], drain_jobs
) -> None:
    pid, _, rid = await _queued_run(client, auth_headers)
    cancelled = await client.post(f"{API}/projects/{pid}/runs/{rid}/cancel", headers=auth_headers)
    assert cancelled.status_code == 202
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["error"]["code"] == "cancelled"
    await drain_jobs()  # the queued job finds a terminal run and does nothing
    detail = (await client.get(f"{API}/projects/{pid}/runs/{rid}", headers=auth_headers)).json()
    assert detail["status"] == "cancelled"
    assert detail["node_runs"] == []
    stream = await client.get(f"{API}/projects/{pid}/runs/{rid}/stream", headers=auth_headers)
    assert [m["event"] for m in _parse_sse(stream.text)] == ["run.queued", "run.cancelled"]
    again = await client.post(f"{API}/projects/{pid}/runs/{rid}/cancel", headers=auth_headers)
    assert again.json()["status"] == "cancelled"
