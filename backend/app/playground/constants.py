"""Playground message roles/statuses and built-in graph node ids."""

from enum import StrEnum


class MessageRole(StrEnum):
    """Who authored a message."""

    USER = "user"
    ASSISTANT = "assistant"


class MessageStatus(StrEnum):
    """Assistant messages are pending until their run finishes."""

    PENDING = "pending"
    COMPLETE = "complete"
    FAILED = "failed"


QUESTION_NODE_ID = "question"
KNOWLEDGE_BASE_NODE_ID = "knowledge_base"
RETRIEVER_NODE_ID = "retriever"
PROMPT_NODE_ID = "prompt"
LLM_NODE_ID = "llm"
ANSWER_NODE_ID = "answer"
