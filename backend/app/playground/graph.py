"""Builds the built-in RAG graph executed for playground questions.

``Input -> Knowledge Base -> Retriever -> Prompt Template -> LLM -> Output``; the
question feeds both the retriever query and the prompt. Only values set in the
PlaygroundConfig are written, so node defaults apply otherwise.
"""

import uuid
from typing import Any

from app.flows.schema import FlowEdge, FlowGraph, FlowNode, Position
from app.nodes.core.input import INPUT_NODE_TYPE
from app.nodes.core.output import OUTPUT_NODE_TYPE, OUTPUT_VALUE_PORT
from app.playground.constants import (
    ANSWER_NODE_ID,
    KNOWLEDGE_BASE_NODE_ID,
    LLM_NODE_ID,
    PROMPT_NODE_ID,
    QUESTION_NODE_ID,
    RETRIEVER_NODE_ID,
)
from app.playground.schemas import PlaygroundConfig

KNOWLEDGE_BASE_NODE_TYPE = "rag.knowledge_base"
RETRIEVER_NODE_TYPE = "rag.retriever"
PROMPT_NODE_TYPE = "rag.prompt_template"
LLM_NODE_TYPE = "rag.llm"

_LAYOUT_X_STEP = 260.0


def _present(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


def _edge(source: str, source_port: str, target: str, target_port: str) -> FlowEdge:
    return FlowEdge(
        id=f"{source}.{source_port}->{target}.{target_port}",
        source=source,
        source_port=source_port,
        target=target,
        target_port=target_port,
    )


def build_playground_graph(knowledge_base_id: uuid.UUID, config: PlaygroundConfig) -> FlowGraph:
    """Map a PlaygroundConfig onto the built-in RAG graph's node configs."""
    specs: list[tuple[str, str, dict[str, Any]]] = [
        (QUESTION_NODE_ID, INPUT_NODE_TYPE, {"name": "question"}),
        (
            KNOWLEDGE_BASE_NODE_ID,
            KNOWLEDGE_BASE_NODE_TYPE,
            {"knowledge_base_id": str(knowledge_base_id)},
        ),
        (
            RETRIEVER_NODE_ID,
            RETRIEVER_NODE_TYPE,
            _present(
                {
                    "top_k": config.top_k,
                    "score_threshold": config.score_threshold,
                    "metadata_filter": config.metadata_filter,
                }
            ),
        ),
        (
            PROMPT_NODE_ID,
            PROMPT_NODE_TYPE,
            _present(
                {
                    "system_prompt": config.system_prompt,
                    "template": config.prompt_template,
                    "no_answer_behavior": config.no_answer_behavior,
                }
            ),
        ),
        (
            LLM_NODE_ID,
            LLM_NODE_TYPE,
            _present(
                {
                    "provider": config.llm_provider,
                    "credential": config.credential,
                    "model": config.model,
                    "temperature": config.temperature,
                    "max_tokens": config.max_tokens,
                }
            ),
        ),
        (ANSWER_NODE_ID, OUTPUT_NODE_TYPE, {"name": "answer"}),
    ]
    nodes = [
        FlowNode(
            id=node_id, type=node_type, config=node_config, position=Position(x=i * _LAYOUT_X_STEP)
        )
        for i, (node_id, node_type, node_config) in enumerate(specs)
    ]
    edges = [
        _edge(QUESTION_NODE_ID, "text", RETRIEVER_NODE_ID, "query"),
        _edge(KNOWLEDGE_BASE_NODE_ID, "knowledge_base", RETRIEVER_NODE_ID, "knowledge_base"),
        _edge(QUESTION_NODE_ID, "text", PROMPT_NODE_ID, "question"),
        _edge(RETRIEVER_NODE_ID, "retrieval", PROMPT_NODE_ID, "retrieval"),
        _edge(PROMPT_NODE_ID, "prompt", LLM_NODE_ID, "prompt"),
        _edge(LLM_NODE_ID, "answer", ANSWER_NODE_ID, OUTPUT_VALUE_PORT),
    ]
    return FlowGraph(nodes=nodes, edges=edges)
