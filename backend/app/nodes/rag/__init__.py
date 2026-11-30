"""RAG node handlers (knowledge base, retriever, prompt template, LLM)."""

from app.nodes.contract import NodeHandler
from app.nodes.rag.code_pipeline import CodePipelineNode
from app.nodes.rag.knowledge_base import KnowledgeBaseNode
from app.nodes.rag.llm import LLMNode
from app.nodes.rag.prompt_template import PromptTemplateNode
from app.nodes.rag.retriever import RetrieverNode

RAG_NODE_HANDLERS: list[type[NodeHandler]] = [
    KnowledgeBaseNode,
    RetrieverNode,
    PromptTemplateNode,
    LLMNode,
    CodePipelineNode,
]

__all__ = ["RAG_NODE_HANDLERS"]
