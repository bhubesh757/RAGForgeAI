"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.db.models.api_keys import ApiKey
from app.db.models.audit import AuditEvent
from app.db.models.deployments import Deployment, DeploymentStatus
from app.db.models.evaluations import (
    EvalCase,
    EvalDataset,
    EvalResult,
    EvalResultStatus,
    EvalRun,
    EvalRunStatus,
)
from app.db.models.flows import Flow, FlowVersion
from app.db.models.identity import Organization, User
from app.db.models.jobs import Job, JobStatus
from app.db.models.knowledge import Chunk, Document, DocumentStatus, KbSource, KnowledgeBase
from app.db.models.llm_keys import UserLlmKey
from app.db.models.mcp import McpServer
from app.db.models.pipelines import CodePipeline
from app.db.models.playground import PlaygroundMessage, PlaygroundSession
from app.db.models.projects import Project
from app.db.models.public_chat import Conversation, ConversationMessage, DeploymentShare
from app.db.models.runs import NodeRun, NodeRunStatus, Run, RunEventRecord, RunSource, RunStatus
from app.db.models.secrets import ProjectSecret
from app.db.models.usage import UsageDaily

__all__ = [
    "ApiKey",
    "AuditEvent",
    "Chunk",
    "CodePipeline",
    "Conversation",
    "ConversationMessage",
    "Deployment",
    "DeploymentShare",
    "DeploymentStatus",
    "Document",
    "DocumentStatus",
    "EvalCase",
    "EvalDataset",
    "EvalResult",
    "EvalResultStatus",
    "EvalRun",
    "EvalRunStatus",
    "Flow",
    "FlowVersion",
    "Job",
    "JobStatus",
    "KbSource",
    "KnowledgeBase",
    "McpServer",
    "NodeRun",
    "NodeRunStatus",
    "Organization",
    "PlaygroundMessage",
    "PlaygroundSession",
    "Project",
    "ProjectSecret",
    "Run",
    "RunEventRecord",
    "RunSource",
    "RunStatus",
    "UsageDaily",
    "User",
    "UserLlmKey",
]
