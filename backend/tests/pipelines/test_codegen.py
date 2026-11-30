"""Generated standalone scripts compile and run offline once their I/O is patched."""

import json
from typing import Any

import pytest

from app.pipelines.codegen import generate_code
from app.pipelines.spec import PRESETS, PipelinePreset, PipelineSpec, QueryStrategy
from tests.pipelines.fakes import CORPUS, make_candidate, vec


def load(code: str) -> dict[str, Any]:
    namespace: dict[str, Any] = {"__name__": "generated_pipeline"}
    exec(compile(code, "pipeline.py", "exec"), namespace)  # noqa: S102
    return namespace


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.id)
def test_generated_code_compiles(preset: PipelinePreset) -> None:
    code = generate_code(preset.spec, "My pipeline")
    compile(code, "pipeline.py", "exec")
    assert "My pipeline" in code
    assert "GEMINI_API_KEY" in code
    assert "AIza" not in code


def test_spec_secrets_are_not_embedded() -> None:
    spec = PipelineSpec(provider="gemini", model="m", credential="my-secret-name")
    code = generate_code(spec)
    assert "my-secret-name" not in code
    assert "credential" not in code.split("SPEC = ", 1)[1].splitlines()[0]


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.id)
async def test_generated_graph_answers_offline(preset: PipelinePreset) -> None:
    ns = load(generate_code(preset.spec))
    calls: list[str] = []

    async def embed(text: str) -> list[float]:
        return vec(text)

    async def llm(system: str, prompt: str, max_tokens: int = 1024) -> str:
        calls.append(system)
        if "search queries" in system or "sub-questions" in system:
            return json.dumps({"queries": ["refund policy"]})
        if "Which passages" in system:
            return json.dumps({"relevant": [0, 1]})
        if "Score each passage" in system:
            return json.dumps({"scores": [9, 8, 7, 6]})
        if "Rewrite" in system:
            return "refund policy"
        return "Refunds are available within 30 days [1]."

    ns["embed"] = embed
    ns["llm"] = llm
    ns["INDEX"].extend(make_candidate(text, i) for i, text in enumerate(CORPUS))
    result = await ns["build_graph"]().ainvoke({"question": "What is the refund policy?"})
    assert "Refunds" in result["answer"]
    assert calls, "generate calls the LLM"
    if preset.spec.self_check:
        assert 0 <= result["groundedness"] <= 1


async def test_generated_hyde_and_decompose_variants_run() -> None:
    for strategy in (QueryStrategy.HYDE, QueryStrategy.DECOMPOSE):
        ns = load(generate_code(PipelineSpec(query_strategy=strategy)))

        async def embed(text: str) -> list[float]:
            return vec(text)

        async def llm(system: str, prompt: str, max_tokens: int = 1024) -> str:
            if "sub-questions" in system:
                return json.dumps({"queries": ["shipping time"]})
            return "Shipping takes two business days [1]."

        ns["embed"], ns["llm"] = embed, llm
        ns["INDEX"].extend(make_candidate(text, i) for i, text in enumerate(CORPUS))
        result = await ns["build_graph"]().ainvoke({"question": "How long is shipping?"})
        assert result["answer"]


async def test_generated_no_candidates_returns_no_context_answer() -> None:
    ns = load(generate_code(PipelineSpec()))

    async def embed(text: str) -> list[float]:
        return vec(text)

    async def llm(*_a: Any, **_k: Any) -> str:  # pragma: no cover
        raise AssertionError("must not be called")

    ns["embed"], ns["llm"] = embed, llm
    result = await ns["build_graph"]().ainvoke({"question": "anything"})
    assert "don't know" in result["answer"].lower()


async def test_generated_keyword_search_finds_exact_terms() -> None:
    ns = load(generate_code(PipelineSpec()))
    ns["INDEX"].extend(make_candidate(text, i) for i, text in enumerate(CORPUS))
    hits = await ns["keyword_search"]("KV-4471 warranty", 3, "keyword")
    assert hits
    assert "KV-4471" in hits[0].content
