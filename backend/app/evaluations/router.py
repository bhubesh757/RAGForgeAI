"""Evaluation studio routes: datasets, cases, import/export, runs and results."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import DbSession
from app.auth.dependencies import CurrentUser
from app.evaluations import service
from app.evaluations.schemas import (
    CaseInput,
    CaseList,
    CaseOut,
    CaseUpdate,
    DatasetCreate,
    DatasetExport,
    DatasetList,
    DatasetOut,
    DatasetUpdate,
    EvalResultList,
    EvalRunCreate,
    EvalRunList,
    EvalRunOut,
    ImportRequest,
    ImportResult,
)

router = APIRouter(tags=["evaluations"])
DATASETS = "/projects/{project_id}/eval-datasets"
DATASET = DATASETS + "/{dataset_id}"
CASE = DATASET + "/cases/{case_id}"
RUNS = "/projects/{project_id}/eval-runs"
RUN = RUNS + "/{run_id}"


# ----------------------------------------------------------------------------- datasets
@router.get(DATASETS, response_model=DatasetList)
async def list_datasets(
    project_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> DatasetList:
    """Datasets of the project."""
    return DatasetList(items=await service.list_datasets(session, user, project_id))


@router.post(DATASETS, response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
async def create_dataset(
    project_id: uuid.UUID, body: DatasetCreate, session: DbSession, user: CurrentUser
) -> DatasetOut:
    """Create a dataset (409 on a duplicate name)."""
    dataset = await service.create_dataset(session, user, project_id, body)
    out = await service.dataset_out(session, dataset)
    await session.commit()
    return out


@router.get(DATASET, response_model=DatasetOut)
async def get_dataset(
    project_id: uuid.UUID, dataset_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> DatasetOut:
    """One dataset."""
    dataset = await service.get_dataset(session, user, project_id, dataset_id)
    return await service.dataset_out(session, dataset)


@router.patch(DATASET, response_model=DatasetOut)
async def update_dataset(
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    body: DatasetUpdate,
    session: DbSession,
    user: CurrentUser,
) -> DatasetOut:
    """Rename or re-describe a dataset."""
    dataset = await service.update_dataset(session, user, project_id, dataset_id, body)
    out = await service.dataset_out(session, dataset)
    await session.commit()
    return out


@router.delete(DATASET, status_code=status.HTTP_204_NO_CONTENT)
async def delete_dataset(
    project_id: uuid.UUID, dataset_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> Response:
    """Delete a dataset with its cases and evaluation runs."""
    await service.delete_dataset(session, user, project_id, dataset_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# -------------------------------------------------------------------------------- cases
@router.get(DATASET + "/cases", response_model=CaseList)
async def list_cases(
    project_id: uuid.UUID, dataset_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> CaseList:
    """Cases in position order."""
    cases = await service.list_cases(session, user, project_id, dataset_id)
    return CaseList(items=[service.case_out(case) for case in cases])


@router.post(DATASET + "/cases", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
async def create_case(
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    body: CaseInput,
    session: DbSession,
    user: CurrentUser,
) -> CaseOut:
    """Append one case."""
    case = await service.create_case(session, user, project_id, dataset_id, body)
    out = service.case_out(case)
    await session.commit()
    return out


@router.patch(CASE, response_model=CaseOut)
async def update_case(
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    case_id: uuid.UUID,
    body: CaseUpdate,
    session: DbSession,
    user: CurrentUser,
) -> CaseOut:
    """Update one case."""
    case = await service.update_case(session, user, project_id, dataset_id, case_id, body)
    out = service.case_out(case)
    await session.commit()
    return out


@router.delete(CASE, status_code=status.HTTP_204_NO_CONTENT)
async def delete_case(
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    case_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
) -> Response:
    """Delete one case."""
    await service.delete_case(session, user, project_id, dataset_id, case_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(DATASET + "/import", response_model=ImportResult)
async def import_cases(
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    body: ImportRequest,
    session: DbSession,
    user: CurrentUser,
) -> ImportResult:
    """Append (or replace with) up to 500 cases."""
    imported = await service.import_cases(
        session, user, project_id, dataset_id, body.cases, replace=body.replace
    )
    await session.commit()
    return ImportResult(imported=imported)


@router.get(DATASET + "/export", response_model=DatasetExport)
async def export_dataset(
    project_id: uuid.UUID, dataset_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> DatasetExport:
    """The dataset as a re-importable JSON document."""
    return await service.export_dataset(session, user, project_id, dataset_id)


# --------------------------------------------------------------------------------- runs
@router.post(RUNS, response_model=EvalRunOut, status_code=status.HTTP_202_ACCEPTED)
async def create_eval_run(
    project_id: uuid.UUID, body: EvalRunCreate, session: DbSession, user: CurrentUser
) -> EvalRunOut:
    """Queue an evaluation of a dataset against a flow version or code pipeline."""
    run, dataset_name = await service.create_eval_run(session, user, project_id, body)
    out = service.run_out(run, dataset_name)
    await session.commit()
    return out


@router.get(RUNS, response_model=EvalRunList)
async def list_eval_runs(
    project_id: uuid.UUID,
    session: DbSession,
    user: CurrentUser,
    dataset_id: uuid.UUID | None = None,
) -> EvalRunList:
    """Evaluation runs, newest first (optionally of one dataset)."""
    return EvalRunList(items=await service.list_eval_runs(session, user, project_id, dataset_id))


@router.get(RUN, response_model=EvalRunOut)
async def get_eval_run(
    project_id: uuid.UUID, run_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> EvalRunOut:
    """One evaluation run (poll while queued/running)."""
    return await service.get_eval_run(session, user, project_id, run_id)


@router.get(RUN + "/results", response_model=EvalResultList)
async def list_results(
    project_id: uuid.UUID, run_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> EvalResultList:
    """Per-case results recorded so far, in case order."""
    results = await service.list_results(session, user, project_id, run_id)
    return EvalResultList(items=[service.result_out(result) for result in results])


@router.post(RUN + "/rerun-failed", response_model=EvalRunOut, status_code=status.HTTP_202_ACCEPTED)
async def rerun_failed(
    project_id: uuid.UUID, run_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> EvalRunOut:
    """Queue a new run over the failed cases of a finished run."""
    out = await service.rerun_failed(session, user, project_id, run_id)
    await session.commit()
    return out


@router.post(RUN + "/cancel", response_model=EvalRunOut)
async def cancel_eval_run(
    project_id: uuid.UUID, run_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> EvalRunOut:
    """Cancel a queued or running evaluation (terminal runs are returned unchanged)."""
    out = await service.cancel_eval_run(session, user, project_id, run_id)
    await session.commit()
    return out
