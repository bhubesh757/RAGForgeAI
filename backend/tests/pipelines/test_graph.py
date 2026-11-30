"""LangGraph pipeline: every preset end to end with fake dependencies."""

import json
from typing import Any

import pytest

from app.pipelines.graph import (
    build_graph,
    export_topology,
    run_pipeline,
    stage_names,
)
from app.pipelines.spec import (
    PRESETS,
    PipelineSpec,
    QueryStrategy,
    RerankMode,
    RetrievalMode,
    get_preset,
)
from tests.pipelines.fakes import FakeLLM, make_deps


def finished(events: list[dict[str, Any]]) -> list[str]:
    return [e["node"] for e in events if e["type"] == "node_finished"]


def started(events: list[dict[str, Any]]) -> list[str]:
    return [e["node"] for e in events if e["type"] == "node_started"]


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.id)
@pytest.mark.parametrize("local_demo", [False, True], ids=["llm", "local_demo"])
async def test_every_preset_runs_end_to_end(preset: Any, local_demo: bool) -> None:
    events: list[dict[str, Any]] = []
    llm = FakeLLM(local_demo=local_demo)
    state = await run_pipeline(
        preset.spec, make_deps(llm, events=events), "What is the refund policy?"
    )
    assert state["answer"]
    assert state["citations"], "answer cites [1]"
    assert state["documents"]
    stages = stage_names(preset.spec)
    for stage in stages:
        assert stage in started(events), stage
        assert stage in finished(events), stage
    json.dumps(events)  # events must be JSON-safe for SSE
    if preset.spec.self_check:
        assert 0 <= state["groundedness"] <= 1
        assert isinstance(state["grounded"], bool)
    if local_demo:
        # helper calls (expand/rerank/grade/self-check) use heuristics: only generate hits the LLM
        assert len(llm.requests) == 1


async def test_stage_names_follow_the_spec() -> None:
    assert stage_names(PipelineSpec()) == [
        "analyze_query",
        "retrieve_vector",
        "fuse_rrf",
        "generate",
    ]
    names = stage_names(get_preset("advanced-self-rag").spec)  # type: ignore[union-attr]
    assert names == [
        "analyze_query",
        "expand_query",
        "retrieve_vector",
        "retrieve_keyword",
        "fuse_rrf",
        "mmr",
        "rerank",
        "grade_documents",
        "compress_context",
        "generate",
        "self_check",
    ]
    assert "retrieve_vector" not in stage_names(PipelineSpec(retrieval=RetrievalMode.KEYWORD))


async def test_hybrid_fan_out_joins_once_into_fusion() -> None:
    events: list[dict[str, Any]] = []
    spec = PipelineSpec(retrieval=RetrievalMode.HYBRID)
    state = await run_pipeline(spec, make_deps(events=events), "refund policy")
    assert started(events).count("fuse_rrf") == 1
    assert started(events).count("retrieve_vector") == 1
    assert started(events).count("retrieve_keyword") == 1
    first_fuse = started(events).index("fuse_rrf")
    assert {"retrieve_vector", "retrieve_keyword"} <= set(finished(events)[: first_fuse + 1])
    found_by = {s for c in state["documents"] for s in c.sources}
    assert {"vector", "keyword"} <= found_by


async def test_expand_query_multi_query_adds_queries() -> None:
    state = await run_pipeline(
        PipelineSpec(query_strategy=QueryStrategy.MULTI_QUERY), make_deps(), "refund policy?"
    )
    assert state["queries"][0] == "refund policy?"
    assert "money back" in state["queries"]


async def test_hyde_embeds_the_hypothetical_document() -> None:
    llm = FakeLLM()
    state = await run_pipeline(
        PipelineSpec(query_strategy=QueryStrategy.HYDE), make_deps(llm), "How to get money back?"
    )
    assert state["hyde_document"].startswith("Refunds are available")
    assert any(
        "vector" in " ".join(c.sources) or "hyde" in " ".join(c.sources) for c in state["documents"]
    )


async def test_corrective_rewrite_loop_runs_then_continues() -> None:
    events: list[dict[str, Any]] = []
    llm = FakeLLM(grading=[[], [0, 1]])
    spec = PipelineSpec(
        retrieval=RetrievalMode.HYBRID, grade_documents=True, max_rewrites=2, min_relevant=1
    )
    state = await run_pipeline(spec, make_deps(llm, events=events), "refund policy")
    order = started(events)
    assert order.count("grade_documents") == 2
    assert order.count("rewrite_query") == 1
    assert order.count("retrieve_vector") == 2
    assert order.count("retrieve_keyword") == 2
    assert order.count("fuse_rrf") == 2
    assert order.count("generate") == 1
    assert state["rewrites"] == 1
    assert state["queries"] == ["refund policy purchase"]
    assert state["documents"]


async def test_rewrite_loop_stops_at_max_rewrites() -> None:
    events: list[dict[str, Any]] = []
    llm = FakeLLM(grading=[[], [], [], []])
    spec = PipelineSpec(grade_documents=True, max_rewrites=2)
    deps_counters: dict[str, int] = {}
    state = await run_pipeline(
        spec, make_deps(llm, events=events, counters=deps_counters), "refund policy"
    )
    assert started(events).count("rewrite_query") == 2
    assert started(events).count("grade_documents") == 3
    assert state["rewrites"] == 2
    assert state["finish_reason"] == "no_context"


async def test_zero_max_rewrites_never_loops() -> None:
    events: list[dict[str, Any]] = []
    spec = PipelineSpec(grade_documents=True, max_rewrites=0)
    await run_pipeline(spec, make_deps(FakeLLM(grading=[[]]), events=events), "refund policy")
    assert "rewrite_query" not in started(events)


async def test_generate_without_candidates_skips_the_llm() -> None:
    llm = FakeLLM()
    counters: dict[str, int] = {}
    state = await run_pipeline(
        PipelineSpec(), make_deps(llm, corpus=[], counters=counters), "anything at all"
    )
    assert state["finish_reason"] == "no_context"
    assert state["citations"] == []
    assert state["documents"] == []
    assert llm.requests == []
    assert "don't" in state["answer"].lower() or "not" in state["answer"].lower()


async def test_node_failure_emits_node_failed() -> None:
    events: list[dict[str, Any]] = []
    deps = make_deps(events=events)

    async def boom(_text: str) -> list[float]:
        raise RuntimeError("embedding exploded")

    deps.embed = boom
    with pytest.raises(RuntimeError):
        await run_pipeline(PipelineSpec(), deps, "q")
    failed = [e for e in events if e["type"] == "node_failed"]
    assert failed
    assert failed[0]["node"] == "retrieve_vector"
    assert failed[0]["error"] == "RuntimeError"  # no message leaked


async def test_llm_rerank_orders_by_scores() -> None:
    spec = PipelineSpec(rerank=RerankMode.LLM, top_k=3)
    state = await run_pipeline(spec, make_deps(FakeLLM()), "refund policy")
    scores = [c.score for c in state["documents"]]
    assert scores == sorted(scores, reverse=True)


async def test_mmr_and_compress_stages() -> None:
    spec = PipelineSpec(mmr=True, compress_context=True, top_k=2)
    state = await run_pipeline(spec, make_deps(FakeLLM()), "refund policy")
    assert len(state["documents"]) <= 2


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.id)
def test_export_topology(preset: Any) -> None:
    topo = export_topology(preset.spec)
    ids = {n["id"] for n in topo["nodes"]}
    assert {"__start__", "__end__"} <= ids
    assert set(stage_names(preset.spec)) <= ids
    assert set(topo["layout"]) == ids
    for node_id, pos in topo["layout"].items():
        assert set(pos) == {"column", "row"}, node_id
    assert all(e["source"] in ids and e["target"] in ids for e in topo["edges"])
    json.dumps(topo)
    conditional = [e for e in topo["edges"] if e["conditional"]]
    if preset.spec.grade_documents:
        assert {e["label"] for e in conditional if e["source"] == "grade_documents"} == {
            "continue",
            "rewrite",
        }
        back = {(e["source"], e["target"]) for e in topo["edges"] if e["source"] == "rewrite_query"}
        assert ("rewrite_query", "retrieve_vector") in back
        assert "rewrite_query" in ids
    else:
        assert conditional == []
        assert "rewrite_query" not in ids


def test_topology_layout_is_left_to_right() -> None:
    topo = export_topology(get_preset("hybrid-rrf").spec)  # type: ignore[union-attr]
    layout = topo["layout"]
    assert layout["__start__"]["column"] == 0
    assert layout["retrieve_vector"]["column"] == layout["retrieve_keyword"]["column"]
    assert layout["retrieve_vector"]["row"] != layout["retrieve_keyword"]["row"]
    assert layout["fuse_rrf"]["column"] > layout["retrieve_vector"]["column"]
    assert layout["__end__"]["column"] > layout["generate"]["column"]


def test_build_graph_compiles_for_all_presets() -> None:
    for preset in PRESETS:
        assert build_graph(preset.spec, make_deps()) is not None
