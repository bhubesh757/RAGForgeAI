"""The built-in playground graph maps config onto node configs and validates."""

import uuid

from app.core.config import Settings
from app.flows.validation import has_errors, validate_graph
from app.playground.graph import build_playground_graph
from app.playground.schemas import PlaygroundConfig
from tests.runtime.fixtures import unit_registry


async def test_graph_shape_and_config_mapping(settings: Settings) -> None:
    kb_id = uuid.uuid4()
    config = PlaygroundConfig(
        top_k=3,
        prompt_template="T {question}",
        llm_provider="p",
        temperature=0.5,
        no_answer_behavior="answer_anyway",
    )
    flow = build_playground_graph(kb_id, config)
    by_id = {n.id: n for n in flow.nodes}
    assert [n.type for n in flow.nodes] == [
        "core.input",
        "rag.knowledge_base",
        "rag.retriever",
        "rag.prompt_template",
        "rag.llm",
        "core.output",
    ]
    assert by_id["knowledge_base"].config == {"knowledge_base_id": str(kb_id)}
    assert by_id["retriever"].config == {"top_k": 3}
    assert by_id["prompt"].config == {
        "template": "T {question}",
        "no_answer_behavior": "answer_anyway",
    }
    assert by_id["llm"].config == {"provider": "p", "temperature": 0.5}
    issues = await validate_graph(flow, registry=unit_registry(), settings=settings, context=None)
    assert not has_errors(issues), issues


async def test_graph_is_valid_against_real_rag_nodes(settings: Settings) -> None:
    from app.nodes.registry import get_node_registry

    config = PlaygroundConfig(
        top_k=3,
        score_threshold=0.1,
        metadata_filter={"lang": "en"},
        system_prompt="S",
        prompt_template="Q: {question}",
        llm_provider="local-extractive",
        model="m",
        temperature=0.1,
        max_tokens=50,
        no_answer_behavior="refuse",
    )
    flow = build_playground_graph(uuid.uuid4(), config)
    issues = await validate_graph(
        flow, registry=get_node_registry(), settings=settings, context=None
    )
    assert not has_errors(issues), issues
