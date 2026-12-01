"""One-click sample project (Contract O): bundled content only, no network.

Creates "RAGForge Handbook (sample)" with a knowledge base of the bundled Markdown docs
(local-hash embeddings, so it works without any key), a RAG Q&A flow and version 1, a
deployment with a *disabled* share, and an eval dataset whose first run is queued 20 s later so
the documents are usually indexed first (cases that run earlier fail honestly).
"""

import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_keys.rate_limit import SlidingWindowRateLimiter
from app.core.config import Settings
from app.db.base import utcnow
from app.db.models import Job, Project, User
from app.deployments import service as deployments
from app.deployments.schemas import DeploymentCreate
from app.evaluations import service as evaluations
from app.evaluations.schemas import CaseInput, DatasetCreate, EvalRunCreate, FlowTarget
from app.flows import service as flows
from app.flows.schemas import FlowCreate
from app.flows.templates.definitions import get_flow_template
from app.jobs.contract import JobKind
from app.knowledge_bases import documents
from app.knowledge_bases import service as knowledge_bases
from app.knowledge_bases.schemas import KnowledgeBaseCreate
from app.projects.schemas import ProjectCreate
from app.projects.service import create_project
from app.providers.embeddings.local_hash import LOCAL_HASH_PROVIDER_ID
from app.public_chat import shares
from app.public_chat.schemas import ShareUpdate

SAMPLE_PROJECT_NAME = "RAGForge Handbook (sample)"
SAMPLE_PROJECT_DESCRIPTION = (
    "A ready-made project to explore RAGForge: a handbook knowledge base, a RAG Q&A flow, "
    "a deployment you can share and an evaluation report."
)
SAMPLE_KB_NAME = "RAGForge Handbook"
SAMPLE_FLOW_NAME = "Handbook Q&A"
SAMPLE_FLOW_TEMPLATE = "rag-qa"
SAMPLE_DEPLOYMENT_NAME = "Handbook assistant"
SAMPLE_DATASET_NAME = "Handbook questions"
SAMPLE_SHARE = ShareUpdate(
    enabled=False,
    title="RAGForge Handbook assistant",
    welcome_message="Hi! Ask me anything about RAGForge. Answers cite the handbook.",
    starter_questions=[
        "What is a code pipeline?",
        "How do website sources work?",
        "Does RAGForge support MCP?",
    ],
)
SAMPLE_DATA_DIR = Path(__file__).resolve().parent / "sample_data"
EVAL_DELAY = timedelta(seconds=20)
_HOUR_SECONDS = 3600.0

SAMPLE_CASES: tuple[tuple[str, str, str], ...] = (
    (
        "What is a code pipeline?",
        "A retrieval pipeline described as a LangGraph graph, edited in Pipeline Studio.",
        "04-code-pipelines.md",
    ),
    (
        "Which file types can I upload to a knowledge base?",
        "PDF, DOCX, TXT, Markdown and CSV files.",
        "02-knowledge-bases.md",
    ),
    (
        "How many pages can a website source import?",
        "At most 20 pages per source.",
        "02-knowledge-bases.md",
    ),
    (
        "Which variables can a Prompt Template use?",
        "{question}, {context} and {history}.",
        "03-flows-and-nodes.md",
    ),
    (
        "How is the grounded badge computed?",
        "It is the share of the answer's content words that appear in the retrieved sources.",
        "05-evaluation-and-monitoring.md",
    ),
    (
        "How do I roll back a deployment?",
        "Re-pin the deployment to an earlier flow version.",
        "06-deployments-and-sharing.md",
    ),
    (
        "Does RAGForge support MCP?",
        "Yes, it exposes an MCP server and flows can call MCP tools.",
        "06-deployments-and-sharing.md",
    ),
    (
        "What happens without an LLM key?",
        "Local demo mode: local hashing embeddings and extractive answers.",
        "01-what-is-ragforge.md",
    ),
)

sample_rate_limiter = SlidingWindowRateLimiter()
"""Per-user creations per hour (in memory; one Render instance)."""


def sample_documents() -> list[Path]:
    """The bundled handbook documents, in order."""
    return sorted(SAMPLE_DATA_DIR.glob("*.md"))


async def find_sample_project(session: AsyncSession, user: User) -> Project | None:
    """The organization's existing sample project, if any."""
    return await session.scalar(
        select(Project)
        .where(
            Project.organization_id == user.organization_id,
            Project.name == SAMPLE_PROJECT_NAME,
        )
        .order_by(Project.created_at)
        .limit(1)
    )


async def create_sample_project(
    session: AsyncSession, user: User, settings: Settings
) -> tuple[Project, bool]:
    """Return ``(project, created)``; reuses the organization's sample project if present.

    Raises RateLimitedError (429) beyond ``sample_project_per_hour`` creations per user.
    The caller commits.
    """
    existing = await find_sample_project(session, user)
    if existing is not None:
        return existing, False
    sample_rate_limiter.hit(
        ("sample-project", user.id), limit=settings.sample_project_per_hour, window=_HOUR_SECONDS
    )
    project = await create_project(
        session,
        user,
        ProjectCreate(name=SAMPLE_PROJECT_NAME, description=SAMPLE_PROJECT_DESCRIPTION),
    )
    knowledge_base = await knowledge_bases.create_knowledge_base(
        session,
        user,
        project.id,
        KnowledgeBaseCreate(
            name=SAMPLE_KB_NAME,
            description="The RAGForge handbook (bundled sample content).",
            embedding_provider=LOCAL_HASH_PROVIDER_ID,
        ),
        settings,
    )
    for path in sample_documents():
        await documents.upload_document(
            session,
            user,
            project.id,
            knowledge_base.id,
            filename=path.name,
            data=path.read_bytes(),
            settings=settings,
        )
    template = get_flow_template(SAMPLE_FLOW_TEMPLATE)
    if template is None:  # pragma: no cover  (built-in template)
        raise RuntimeError("The RAG Q&A flow template is missing")
    flow = await flows.create_flow(
        session,
        user,
        project.id,
        FlowCreate(
            name=SAMPLE_FLOW_NAME,
            description=template.description,
            graph=template.build(knowledge_base.id),
        ),
        settings,
    )
    await flows.create_version(session, user, project.id, flow.id, "Sample project", settings)
    row = await deployments.create_deployment(
        session, user, project.id, DeploymentCreate(flow_id=flow.id, name=SAMPLE_DEPLOYMENT_NAME)
    )
    await shares.put_share(session, user, project.id, row.deployment.id, SAMPLE_SHARE, settings)
    dataset = await evaluations.create_dataset(
        session,
        user,
        project.id,
        DatasetCreate(
            name=SAMPLE_DATASET_NAME, description="Questions about the bundled handbook."
        ),
    )
    await evaluations.import_cases(
        session,
        user,
        project.id,
        dataset.id,
        [
            CaseInput(question=question, expected_answer=answer, expected_sources=[source])
            for question, answer, source in SAMPLE_CASES
        ],
        replace=False,
    )
    eval_run, _ = await evaluations.create_eval_run(
        session,
        user,
        project.id,
        EvalRunCreate(dataset_id=dataset.id, target=FlowTarget(kind="flow", flow_id=flow.id)),
    )
    await _delay_eval_job(session, eval_run.id)
    await session.refresh(project)
    return project, True


async def _delay_eval_job(session: AsyncSession, eval_run_id: uuid.UUID) -> None:
    """Let ingestion go first: the eval job becomes claimable ``EVAL_DELAY`` from now."""
    await session.execute(
        update(Job)
        .where(
            Job.kind == JobKind.RUN_EVALUATION.value,
            Job.payload["eval_run_id"].astext == str(eval_run_id),
        )
        .values(run_after=utcnow() + EVAL_DELAY)
    )
