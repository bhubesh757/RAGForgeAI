"""Job handler registry: job kind -> handler (see app.jobs.contract.JobHandler)."""

from collections.abc import Mapping

from app.evaluations.runner import handle_run_evaluation_job
from app.ingestion.pipeline import handle_ingest_job
from app.jobs.contract import JobHandler, JobKind
from app.knowledge_bases.sources_service import handle_sync_source_job
from app.runtime.executor import handle_execute_run_job

JOB_HANDLERS: Mapping[str, JobHandler] = {
    JobKind.INGEST_DOCUMENT.value: handle_ingest_job,
    JobKind.EXECUTE_RUN.value: handle_execute_run_job,
    JobKind.RUN_EVALUATION.value: handle_run_evaluation_job,
    JobKind.SYNC_SOURCE.value: handle_sync_source_job,
}
