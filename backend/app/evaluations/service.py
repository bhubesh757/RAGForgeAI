"""Evaluation datasets, cases and runs (creation, listing, re-run, cancel).

Execution happens in the worker (``app.evaluations.runner``); everything here runs in the
request transaction and is access-checked against the caller's organization.
"""

import uuid
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.db.base import utcnow
from app.db.models import (
    EvalCase,
    EvalDataset,
    EvalResult,
    EvalResultStatus,
    EvalRun,
    EvalRunStatus,
    Flow,
    FlowVersion,
    User,
)
from app.evaluations.schemas import (
    EVALUATOR_VERSION,
    MAX_DATASET_CASES,
    CaseInput,
    CaseOut,
    CaseUpdate,
    DatasetCreate,
    DatasetExport,
    DatasetOut,
    DatasetUpdate,
    EvalConfig,
    EvalResultOut,
    EvalRunCreate,
    EvalRunOut,
    FlowTarget,
    PipelineTarget,
)
from app.jobs.contract import JobKind
from app.jobs.queue import enqueue_job
from app.knowledge_bases.service import get_knowledge_base
from app.nodes.core.input import INPUT_NODE_TYPE
from app.pipelines.service import get_project_pipeline
from app.pipelines.spec import PipelineSpec
from app.projects.access import get_accessible_project

ACTIVE_STATUSES = (EvalRunStatus.QUEUED, EvalRunStatus.RUNNING)
TERMINAL_STATUSES = frozenset(
    {EvalRunStatus.SUCCEEDED, EvalRunStatus.FAILED, EvalRunStatus.CANCELLED}
)
CANCELLED_ERROR = {"code": "cancelled", "message": "The evaluation was cancelled"}
RUN_LIST_LIMIT = 200


# ------------------------------------------------------------------------------ helpers
def case_out(case: EvalCase) -> CaseOut:
    """API shape of a case."""
    return CaseOut(
        id=case.id,
        dataset_id=case.dataset_id,
        position=case.position,
        question=case.question,
        expected_answer=case.expected_answer,
        expected_sources=list(case.expected_sources or []),
        metadata=dict(case.case_metadata or {}),
    )


def result_out(result: EvalResult) -> EvalResultOut:
    """API shape of a case result."""
    return EvalResultOut.model_validate(
        {
            "id": result.id,
            "case_id": result.case_id,
            "position": result.position,
            "question": result.question,
            "expected_answer": result.expected_answer,
            "expected_sources": list(result.expected_sources or []),
            "status": result.status,
            "answer": result.answer,
            "retrieved": list(result.retrieved or []),
            "metrics": dict(result.metrics or {}),
            "run_id": result.run_id,
            "duration_ms": result.duration_ms,
            "error": result.error,
        }
    )


def run_out(run: EvalRun, dataset_name: str) -> EvalRunOut:
    """API shape of an evaluation run."""
    return EvalRunOut.model_validate(
        {
            "id": run.id,
            "project_id": run.project_id,
            "dataset_id": run.dataset_id,
            "dataset_name": dataset_name,
            "target": run.target,
            "target_label": run.target_label,
            "config": run.config,
            "evaluator_version": run.evaluator_version,
            "status": run.status,
            "total": run.total,
            "completed": run.completed,
            "failed": run.failed,
            "summary": run.summary,
            "error": run.error,
            "rerun_of": run.rerun_of,
            "created_at": run.created_at,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
        }
    )


async def _case_count(session: AsyncSession, dataset_id: uuid.UUID) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(EvalCase).where(EvalCase.dataset_id == dataset_id)
        )
        or 0
    )


def _dataset_out(dataset: EvalDataset, case_count: int) -> DatasetOut:
    return DatasetOut(
        id=dataset.id,
        project_id=dataset.project_id,
        name=dataset.name,
        description=dataset.description,
        case_count=case_count,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )


async def dataset_out(session: AsyncSession, dataset: EvalDataset) -> DatasetOut:
    """API shape of a dataset (with its case count)."""
    return _dataset_out(dataset, await _case_count(session, dataset.id))


async def _flush_dataset(session: AsyncSession, name: str) -> None:
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise ConflictError(f"A dataset named '{name}' already exists in this project") from None


async def _project_dataset(
    session: AsyncSession, project_id: uuid.UUID, dataset_id: uuid.UUID, *, lock: bool = False
) -> EvalDataset:
    statement = select(EvalDataset).where(
        EvalDataset.id == dataset_id, EvalDataset.project_id == project_id
    )
    if lock:
        statement = statement.with_for_update()
    dataset = await session.scalar(statement)
    if dataset is None:
        raise NotFoundError("Dataset not found")
    return dataset


async def _touch(session: AsyncSession, dataset: EvalDataset) -> None:
    dataset.updated_at = utcnow()
    await session.flush()


# ----------------------------------------------------------------------------- datasets
async def list_datasets(
    session: AsyncSession, user: User, project_id: uuid.UUID
) -> list[DatasetOut]:
    """Datasets of a project, most recently updated first."""
    project = await get_accessible_project(session, project_id, user)
    counts = (
        select(EvalCase.dataset_id, func.count().label("n"))
        .group_by(EvalCase.dataset_id)
        .subquery()
    )
    rows = await session.execute(
        select(EvalDataset, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.dataset_id == EvalDataset.id)
        .where(EvalDataset.project_id == project.id)
        .order_by(EvalDataset.updated_at.desc(), EvalDataset.id)
    )
    return [_dataset_out(dataset, int(count)) for dataset, count in rows.all()]


async def get_dataset(
    session: AsyncSession, user: User, project_id: uuid.UUID, dataset_id: uuid.UUID
) -> EvalDataset:
    """One dataset of an accessible project or 404."""
    project = await get_accessible_project(session, project_id, user)
    return await _project_dataset(session, project.id, dataset_id)


async def create_dataset(
    session: AsyncSession, user: User, project_id: uuid.UUID, body: DatasetCreate
) -> EvalDataset:
    """Create a dataset (409 on a duplicate name)."""
    project = await get_accessible_project(session, project_id, user)
    dataset = EvalDataset(
        project_id=project.id, name=body.name, description=body.description, created_by=user.id
    )
    session.add(dataset)
    await _flush_dataset(session, body.name)
    await session.refresh(dataset)
    return dataset


async def update_dataset(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    body: DatasetUpdate,
) -> EvalDataset:
    """Rename / re-describe a dataset."""
    dataset = await get_dataset(session, user, project_id, dataset_id)
    if body.name is not None:
        dataset.name = body.name
    if body.description is not None:
        dataset.description = body.description
    await _flush_dataset(session, dataset.name)
    await session.refresh(dataset)
    return dataset


async def delete_dataset(
    session: AsyncSession, user: User, project_id: uuid.UUID, dataset_id: uuid.UUID
) -> None:
    """Delete a dataset with its cases and runs (409 while one of its runs is active)."""
    dataset = await get_dataset(session, user, project_id, dataset_id)
    active = await session.scalar(
        select(func.count())
        .select_from(EvalRun)
        .where(EvalRun.dataset_id == dataset.id, EvalRun.status.in_(ACTIVE_STATUSES))
    )
    if active:
        raise ConflictError("Cancel the dataset's running evaluations before deleting it")
    await session.delete(dataset)
    await session.flush()


# -------------------------------------------------------------------------------- cases
async def _ordered_cases(session: AsyncSession, dataset_id: uuid.UUID) -> list[EvalCase]:
    rows = await session.scalars(
        select(EvalCase)
        .where(EvalCase.dataset_id == dataset_id)
        .order_by(EvalCase.position, EvalCase.created_at, EvalCase.id)
    )
    return list(rows)


async def list_cases(
    session: AsyncSession, user: User, project_id: uuid.UUID, dataset_id: uuid.UUID
) -> list[EvalCase]:
    """Cases of a dataset in position order."""
    dataset = await get_dataset(session, user, project_id, dataset_id)
    return await _ordered_cases(session, dataset.id)


async def _next_position(session: AsyncSession, dataset_id: uuid.UUID) -> int:
    current = await session.scalar(
        select(func.max(EvalCase.position)).where(EvalCase.dataset_id == dataset_id)
    )
    return 0 if current is None else int(current) + 1


def _new_case(dataset_id: uuid.UUID, position: int, body: CaseInput) -> EvalCase:
    return EvalCase(
        dataset_id=dataset_id,
        position=position,
        question=body.question,
        expected_answer=body.expected_answer,
        expected_sources=list(body.expected_sources),
        case_metadata=dict(body.metadata),
    )


async def _check_capacity(session: AsyncSession, dataset_id: uuid.UUID, adding: int) -> None:
    if await _case_count(session, dataset_id) + adding > MAX_DATASET_CASES:
        raise ValidationFailedError(f"A dataset can hold at most {MAX_DATASET_CASES} cases")


async def create_case(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    body: CaseInput,
) -> EvalCase:
    """Append a case to a dataset."""
    project = await get_accessible_project(session, project_id, user)
    dataset = await _project_dataset(session, project.id, dataset_id, lock=True)
    await _check_capacity(session, dataset.id, 1)
    case = _new_case(dataset.id, await _next_position(session, dataset.id), body)
    session.add(case)
    await _touch(session, dataset)
    await session.refresh(case)
    return case


async def _get_case(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    case_id: uuid.UUID,
) -> tuple[EvalDataset, EvalCase]:
    dataset = await get_dataset(session, user, project_id, dataset_id)
    case = await session.scalar(
        select(EvalCase).where(EvalCase.id == case_id, EvalCase.dataset_id == dataset.id)
    )
    if case is None:
        raise NotFoundError("Case not found")
    return dataset, case


async def update_case(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    case_id: uuid.UUID,
    body: CaseUpdate,
) -> EvalCase:
    """Partial update of a case."""
    dataset, case = await _get_case(session, user, project_id, dataset_id, case_id)
    fields = body.model_fields_set
    if body.question is not None:
        case.question = body.question
    if "expected_answer" in fields:
        case.expected_answer = body.expected_answer
    if body.expected_sources is not None:
        case.expected_sources = list(body.expected_sources)
    if body.metadata is not None:
        case.case_metadata = dict(body.metadata)
    if body.position is not None:
        case.position = body.position
    await _touch(session, dataset)
    await session.refresh(case)
    return case


async def delete_case(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    case_id: uuid.UUID,
) -> None:
    """Delete a case (results that referenced it keep their copy of the question)."""
    dataset, case = await _get_case(session, user, project_id, dataset_id, case_id)
    await session.delete(case)
    await _touch(session, dataset)


async def import_cases(
    session: AsyncSession,
    user: User,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    cases: list[CaseInput],
    *,
    replace: bool,
) -> int:
    """Append (or, with ``replace``, substitute) cases; returns how many were imported."""
    project = await get_accessible_project(session, project_id, user)
    dataset = await _project_dataset(session, project.id, dataset_id, lock=True)
    if replace:
        await session.execute(delete(EvalCase).where(EvalCase.dataset_id == dataset.id))
    await _check_capacity(session, dataset.id, len(cases))
    start = await _next_position(session, dataset.id)
    session.add_all(_new_case(dataset.id, start + i, body) for i, body in enumerate(cases))
    await _touch(session, dataset)
    return len(cases)


async def export_dataset(
    session: AsyncSession, user: User, project_id: uuid.UUID, dataset_id: uuid.UUID
) -> DatasetExport:
    """The dataset as a re-importable document."""
    dataset = await get_dataset(session, user, project_id, dataset_id)
    cases = await _ordered_cases(session, dataset.id)
    return DatasetExport(
        name=dataset.name,
        description=dataset.description,
        cases=[
            CaseInput(
                question=case.question,
                expected_answer=case.expected_answer,
                expected_sources=list(case.expected_sources or []),
                metadata=dict(case.case_metadata or {}),
            )
            for case in cases
        ],
    )


# --------------------------------------------------------------------------------- runs
def _case_snapshot(case: EvalCase) -> dict[str, Any]:
    return {
        "case_id": str(case.id),
        "position": case.position,
        "question": case.question,
        "expected_answer": case.expected_answer,
        "expected_sources": list(case.expected_sources or []),
    }


async def _resolve_flow_target(
    session: AsyncSession, project_id: uuid.UUID, target: FlowTarget
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    flow = await session.scalar(
        select(Flow).where(Flow.id == target.flow_id, Flow.project_id == project_id)
    )
    if flow is None:
        raise NotFoundError("Flow not found")
    number = target.version or flow.latest_version
    if number < 1:
        raise ValidationFailedError(
            "Save a version of the flow before evaluating it", details={"field": "target.version"}
        )
    version = await session.scalar(
        select(FlowVersion).where(FlowVersion.flow_id == flow.id, FlowVersion.version == number)
    )
    if version is None:
        raise NotFoundError("Flow version not found")
    graph = dict(version.graph)
    if not any(node.get("type") == INPUT_NODE_TYPE for node in graph.get("nodes", [])):
        raise ValidationFailedError(
            "The flow needs an Input node to receive the question",
            details={"field": "target.flow_id"},
        )
    public = {"kind": "flow", "flow_id": str(flow.id), "version": number}
    snapshot = {"flow_id": str(flow.id), "version": number, "graph": graph}
    return public, f"{flow.name} v{number}", snapshot


async def _resolve_pipeline_target(
    session: AsyncSession, project_id: uuid.UUID, target: PipelineTarget
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    spec = target.spec
    kb_id = target.knowledge_base_id
    name = "Custom pipeline"
    if target.pipeline_id is not None:
        saved = await get_project_pipeline(session, project_id, target.pipeline_id)
        spec = PipelineSpec.model_validate(saved.spec)
        kb_id = kb_id or saved.knowledge_base_id
        name = saved.name
    if kb_id is None:
        raise ValidationFailedError(
            "Choose a knowledge base to evaluate the pipeline against",
            details={"field": "target.knowledge_base_id"},
        )
    knowledge_base = await get_knowledge_base(session, project_id, kb_id)
    resolved = spec or PipelineSpec()
    public = {
        "kind": "pipeline",
        "pipeline_id": str(target.pipeline_id) if target.pipeline_id else None,
        "spec": target.spec.model_dump(mode="json") if target.spec else None,
        "knowledge_base_id": str(knowledge_base.id),
    }
    snapshot = {
        "spec": resolved.model_dump(mode="json"),
        "knowledge_base_id": str(knowledge_base.id),
    }
    return public, f"{name} · {knowledge_base.name}", snapshot


async def _enqueue(session: AsyncSession, run: EvalRun) -> None:
    await enqueue_job(session, JobKind.RUN_EVALUATION, {"eval_run_id": str(run.id)}, run.project_id)


async def create_eval_run(
    session: AsyncSession, user: User, project_id: uuid.UUID, body: EvalRunCreate
) -> tuple[EvalRun, str]:
    """Snapshot the dataset + target, insert a queued run and enqueue its job."""
    project = await get_accessible_project(session, project_id, user)
    dataset = await _project_dataset(session, project.id, body.dataset_id)
    cases = await _ordered_cases(session, dataset.id)
    if not cases:
        raise ValidationFailedError(
            "Add at least one case to the dataset first", details={"field": "dataset_id"}
        )
    if isinstance(body.target, FlowTarget):
        target, label, resolved = await _resolve_flow_target(session, project.id, body.target)
    else:
        target, label, resolved = await _resolve_pipeline_target(session, project.id, body.target)
    run = _new_run(
        project_id=project.id,
        dataset_id=dataset.id,
        target=target,
        label=label,
        config=body.config,
        snapshot={"target": resolved, "cases": [_case_snapshot(c) for c in cases]},
        user=user,
        rerun_of=None,
    )
    session.add(run)
    await session.flush()
    await _enqueue(session, run)
    await session.refresh(run)
    return run, dataset.name


def _new_run(
    *,
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    target: dict[str, Any],
    label: str,
    config: EvalConfig,
    snapshot: dict[str, Any],
    user: User,
    rerun_of: uuid.UUID | None,
) -> EvalRun:
    return EvalRun(
        project_id=project_id,
        dataset_id=dataset_id,
        target=target,
        target_label=label[:300],
        config=config.model_dump(mode="json"),
        evaluator_version=EVALUATOR_VERSION,
        status=EvalRunStatus.QUEUED,
        total=len(snapshot["cases"]),
        completed=0,
        failed=0,
        snapshot=snapshot,
        cancel_requested=False,
        rerun_of=rerun_of,
        created_by=user.id,
    )


async def _project_run(
    session: AsyncSession, project_id: uuid.UUID, run_id: uuid.UUID, *, lock: bool = False
) -> EvalRun:
    statement = select(EvalRun).where(EvalRun.id == run_id, EvalRun.project_id == project_id)
    if lock:
        statement = statement.with_for_update()
    run = await session.scalar(statement)
    if run is None:
        raise NotFoundError("Evaluation run not found")
    return run


async def _dataset_name(session: AsyncSession, dataset_id: uuid.UUID) -> str:
    return str(await session.scalar(select(EvalDataset.name).where(EvalDataset.id == dataset_id)))


async def list_eval_runs(
    session: AsyncSession, user: User, project_id: uuid.UUID, dataset_id: uuid.UUID | None
) -> list[EvalRunOut]:
    """Runs of a project (optionally of one dataset), newest first."""
    project = await get_accessible_project(session, project_id, user)
    statement = (
        select(EvalRun, EvalDataset.name)
        .join(EvalDataset, EvalDataset.id == EvalRun.dataset_id)
        .where(EvalRun.project_id == project.id)
        .order_by(EvalRun.created_at.desc(), EvalRun.id)
        .limit(RUN_LIST_LIMIT)
    )
    if dataset_id is not None:
        statement = statement.where(EvalRun.dataset_id == dataset_id)
    rows = await session.execute(statement)
    return [run_out(run, name) for run, name in rows.all()]


async def get_eval_run(
    session: AsyncSession, user: User, project_id: uuid.UUID, run_id: uuid.UUID
) -> EvalRunOut:
    """One evaluation run."""
    project = await get_accessible_project(session, project_id, user)
    run = await _project_run(session, project.id, run_id)
    return run_out(run, await _dataset_name(session, run.dataset_id))


async def list_results(
    session: AsyncSession, user: User, project_id: uuid.UUID, run_id: uuid.UUID
) -> list[EvalResult]:
    """Case results recorded so far, in case order."""
    project = await get_accessible_project(session, project_id, user)
    run = await _project_run(session, project.id, run_id)
    rows = await session.scalars(
        select(EvalResult).where(EvalResult.eval_run_id == run.id).order_by(EvalResult.ordinal)
    )
    return list(rows)


async def rerun_failed(
    session: AsyncSession, user: User, project_id: uuid.UUID, run_id: uuid.UUID
) -> EvalRunOut:
    """A new run of the same target over the cases that failed (current case text is used
    when the case still exists). 409 while the run is active or when nothing failed."""
    project = await get_accessible_project(session, project_id, user)
    original = await _project_run(session, project.id, run_id)
    if original.status not in TERMINAL_STATUSES:
        raise ConflictError("Wait for the evaluation to finish before re-running failed cases")
    failed = list(
        await session.scalars(
            select(EvalResult)
            .where(
                EvalResult.eval_run_id == original.id,
                EvalResult.status == EvalResultStatus.FAILED,
            )
            .order_by(EvalResult.ordinal)
        )
    )
    if not failed:
        raise ConflictError("This evaluation has no failed cases to re-run")
    case_ids = [r.case_id for r in failed if r.case_id is not None]
    current = {
        case.id: case
        for case in await session.scalars(select(EvalCase).where(EvalCase.id.in_(case_ids)))
    }
    cases: list[dict[str, Any]] = []
    for result in failed:
        case = current.get(result.case_id) if result.case_id else None
        if case is not None:
            cases.append(_case_snapshot(case))
        else:
            cases.append(
                {
                    "case_id": None,
                    "position": result.position,
                    "question": result.question,
                    "expected_answer": result.expected_answer,
                    "expected_sources": list(result.expected_sources or []),
                }
            )
    run = _new_run(
        project_id=original.project_id,
        dataset_id=original.dataset_id,
        target=dict(original.target),
        label=original.target_label,
        config=EvalConfig.model_validate(original.config),
        snapshot={"target": original.snapshot.get("target", {}), "cases": cases},
        user=user,
        rerun_of=original.id,
    )
    session.add(run)
    await session.flush()
    await _enqueue(session, run)
    await session.refresh(run)
    return run_out(run, await _dataset_name(session, run.dataset_id))


async def cancel_eval_run(
    session: AsyncSession, user: User, project_id: uuid.UUID, run_id: uuid.UUID
) -> EvalRunOut:
    """Cancel a queued run now, or ask the worker to stop a running one after its current
    case (terminal runs are returned unchanged)."""
    project = await get_accessible_project(session, project_id, user)
    run = await _project_run(session, project.id, run_id, lock=True)
    if run.status not in TERMINAL_STATUSES:
        run.cancel_requested = True
        if run.status == EvalRunStatus.QUEUED:
            run.status = EvalRunStatus.CANCELLED
            run.error = dict(CANCELLED_ERROR)
            run.finished_at = utcnow()
        await session.flush()
        await session.refresh(run)
    return run_out(run, await _dataset_name(session, run.dataset_id))
