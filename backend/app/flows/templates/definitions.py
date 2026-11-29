"""Built-in flow templates (multi-agent RAG examples).

Each template builds a :class:`FlowGraph` for an optional knowledge base. Without one the
graph is still created as a draft (KB-dependent nodes then need a KB before it can run).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.flows.schema import FlowEdge, FlowGraph, FlowNode, Position

COLUMN_WIDTH = 280.0
ROW_HEIGHT = 160.0


@dataclass(frozen=True)
class FlowTemplate:
    """A named graph factory."""

    id: str
    name: str
    description: str
    tags: tuple[str, ...]
    build: Callable[[uuid.UUID | None], FlowGraph]

    @property
    def node_count(self) -> int:
        """Nodes in the graph (independent of the KB choice)."""
        return len(self.build(None).nodes)


class _GraphBuilder:
    def __init__(self) -> None:
        self.nodes: list[FlowNode] = []
        self.edges: list[FlowEdge] = []

    def node(
        self, node_id: str, node_type: str, column: int, row: float, label: str, **config: Any
    ) -> None:
        self.nodes.append(
            FlowNode(
                id=node_id,
                type=node_type,
                label=label,
                config=config,
                position=Position(x=column * COLUMN_WIDTH, y=row * ROW_HEIGHT),
            )
        )

    def edge(self, source: str, source_port: str, target: str, target_port: str) -> None:
        self.edges.append(
            FlowEdge(
                id=f"{source}.{source_port}->{target}.{target_port}",
                source=source,
                source_port=source_port,
                target=target,
                target_port=target_port,
            )
        )

    def graph(self) -> FlowGraph:
        return FlowGraph(nodes=self.nodes, edges=self.edges)


def _kb_ids(knowledge_base_id: uuid.UUID | None) -> list[str]:
    return [str(knowledge_base_id)] if knowledge_base_id else []


def build_rag_qa(knowledge_base_id: uuid.UUID | None) -> FlowGraph:
    """Input -> Retriever(KB) -> Prompt -> LLM -> Output."""
    g = _GraphBuilder()
    g.node("question", "core.input", 0, 0, "Question", name="question")
    kb_config = {"knowledge_base_id": str(knowledge_base_id)} if knowledge_base_id else {}
    g.node("kb", "rag.knowledge_base", 0, 1, "Knowledge base", **kb_config)
    g.node("retriever", "rag.retriever", 1, 0.5, "Retriever")
    g.node("prompt", "rag.prompt_template", 2, 0, "Prompt")
    g.node("llm", "rag.llm", 3, 0, "LLM")
    g.node("answer", "core.output", 4, 0, "Answer", name="answer")
    g.edge("question", "text", "retriever", "query")
    g.edge("kb", "knowledge_base", "retriever", "knowledge_base")
    g.edge("question", "text", "prompt", "question")
    g.edge("retriever", "retrieval", "prompt", "retrieval")
    g.edge("llm", "answer", "answer", "value")
    g.edge("prompt", "prompt", "llm", "prompt")
    return g.graph()


def build_agentic_rag(knowledge_base_id: uuid.UUID | None) -> FlowGraph:
    """Input -> tool-using Agent (KB search + calculator + time) -> Output."""
    g = _GraphBuilder()
    g.node("question", "core.input", 0, 0, "Question", name="question")
    g.node(
        "agent",
        "orchestration.agent",
        1,
        0,
        "Research agent",
        system_prompt=(
            "You answer questions about the knowledge base. Always search it first, cite "
            "sources as [n], and use the calculator for any arithmetic."
        ),
        knowledge_base_ids=_kb_ids(knowledge_base_id),
        builtin_tools=["knowledge_base_search", "calculator", "current_time"],
    )
    g.node("answer", "core.output", 2, 0, "Answer", name="answer")
    g.edge("question", "text", "agent", "task")
    g.edge("agent", "answer", "answer", "value")
    return g.graph()


_TRIAGE_ROUTES = [
    {"label": "billing", "description": "Invoices, payments, refunds, pricing, charges"},
    {"label": "technical", "description": "Errors, bugs, setup, integration, outages"},
    {"label": "account", "description": "Login, password, profile, access, account settings"},
]


def build_support_triage(knowledge_base_id: uuid.UUID | None) -> FlowGraph:
    """Router -> one of three specialist agents (or a generalist) -> Merge -> Output."""
    g = _GraphBuilder()
    g.node("ticket", "core.input", 0, 1.5, "Support ticket", name="ticket")
    g.node("router", "orchestration.router", 1, 1.5, "Triage router", routes=_TRIAGE_ROUTES)
    g.edge("ticket", "text", "router", "text")
    specialists = [
        ("billing_agent", "route_a", "Billing specialist", "billing questions"),
        ("technical_agent", "route_b", "Technical specialist", "technical problems"),
        ("account_agent", "route_c", "Account specialist", "account and access issues"),
        ("general_agent", "fallback", "Generalist", "any other support request"),
    ]
    for row, (node_id, port, label, focus) in enumerate(specialists):
        g.node(
            node_id,
            "orchestration.agent",
            2,
            row,
            label,
            system_prompt=(
                f"You are a support specialist for {focus}. Search the knowledge base, "
                "answer the customer politely and cite sources as [n]."
            ),
            knowledge_base_ids=_kb_ids(knowledge_base_id),
            builtin_tools=["knowledge_base_search", "calculator"],
        )
        g.edge("router", port, node_id, "task")
    g.node("merge", "orchestration.merge", 3, 1.5, "Merge")
    for (node_id, _, _, _), merge_port in zip(specialists, ("a", "b", "c", "d"), strict=True):
        g.edge(node_id, "answer", "merge", merge_port)
    g.node("reply", "core.output", 4, 1.5, "Reply", name="reply")
    g.edge("merge", "text", "reply", "value")
    return g.graph()


def build_research_mcp(knowledge_base_id: uuid.UUID | None) -> FlowGraph:
    """Researcher agent (KB + MCP tools) -> Writer agent (context = research) -> Output."""
    g = _GraphBuilder()
    g.node("topic", "core.input", 0, 0, "Research topic", name="topic")
    g.node(
        "researcher",
        "orchestration.agent",
        1,
        0,
        "Researcher",
        system_prompt=(
            "You are a researcher. Gather facts with the available tools (knowledge base and "
            "any connected MCP tools). Report findings as bullet points with [n] citations."
        ),
        knowledge_base_ids=_kb_ids(knowledge_base_id),
        builtin_tools=["knowledge_base_search", "current_time"],
        mcp_server_ids=[],
    )
    g.node(
        "writer",
        "orchestration.agent",
        2,
        0,
        "Writer",
        system_prompt=(
            "You are a technical writer. Turn the research notes in the context into a short, "
            "well-structured brief. Do not add facts that are not in the notes."
        ),
        builtin_tools=[],
    )
    g.node("brief", "core.output", 3, 0, "Brief", name="brief")
    g.edge("topic", "text", "researcher", "task")
    g.edge("topic", "text", "writer", "task")
    g.edge("researcher", "answer", "writer", "context")
    g.edge("writer", "answer", "brief", "value")
    return g.graph()


FLOW_TEMPLATES: tuple[FlowTemplate, ...] = (
    FlowTemplate(
        id="rag-qa",
        name="RAG Q&A",
        description="Classic retrieval-augmented answering: retrieve, prompt, cite sources.",
        tags=("rag", "starter"),
        build=build_rag_qa,
    ),
    FlowTemplate(
        id="agentic-rag",
        name="Agentic RAG (tool-using agent)",
        description=(
            "An agent decides when to search the knowledge base, calculates and answers with "
            "[n] citations; every tool call is shown in the run trace."
        ),
        tags=("agent", "rag", "tools"),
        build=build_agentic_rag,
    ),
    FlowTemplate(
        id="support-triage-router",
        name="Router: support triage → specialist agents",
        description=(
            "An LLM router classifies a ticket as billing / technical / account (or fallback) "
            "and only that specialist agent runs; a merge node returns its reply."
        ),
        tags=("router", "multi-agent", "rag"),
        build=build_support_triage,
    ),
    FlowTemplate(
        id="research-agent-mcp",
        name="Research agent with MCP tools",
        description=(
            "A researcher agent gathers facts from the knowledge base and connected MCP servers; "
            "a writer agent turns the notes into a brief. Add MCP servers to the researcher."
        ),
        tags=("agent", "mcp", "multi-agent"),
        build=build_research_mcp,
    ),
)


def get_flow_template(template_id: str) -> FlowTemplate | None:
    """The template with ``template_id`` or None."""
    return next((template for template in FLOW_TEMPLATES if template.id == template_id), None)
