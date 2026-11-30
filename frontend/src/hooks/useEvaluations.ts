/** Evaluation datasets, cases and runs (contract E); runs poll while queued/running. */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { evalDatasetsApi, evalRunsApi } from "@/services/evaluationApi";
import type {
  EvalCaseInput,
  EvalDatasetInput,
  EvalImportInput,
  EvalRun,
  EvalRunCreateInput,
  EvalRunStatus,
} from "@/types/evaluation";

/** Poll interval for queued/running evaluation runs. */
export const EVAL_POLL_INTERVAL_MS = 2000;

const ACTIVE_STATUSES: ReadonlySet<EvalRunStatus> = new Set(["queued", "running"]);

export function isActiveEvalRun(status: EvalRunStatus | undefined): boolean {
  return status !== undefined && ACTIVE_STATUSES.has(status);
}

/** Refetch interval for a run: poll while active, stop once terminal. */
export function evalRunRefetchInterval(
  run: EvalRun | undefined,
  pollMs: number = EVAL_POLL_INTERVAL_MS,
): number | false {
  return isActiveEvalRun(run?.status) ? pollMs : false;
}

export const evalKeys = {
  datasets: (projectId: string) => ["projects", projectId, "eval-datasets"] as const,
  cases: (projectId: string, datasetId: string) =>
    ["projects", projectId, "eval-datasets", datasetId, "cases"] as const,
  runsRoot: (projectId: string) => ["projects", projectId, "eval-runs"] as const,
  runs: (projectId: string, datasetId: string) =>
    ["projects", projectId, "eval-runs", "list", datasetId] as const,
  run: (projectId: string, runId: string) =>
    ["projects", projectId, "eval-runs", "detail", runId] as const,
  results: (projectId: string, runId: string, status: string, completed: number) =>
    ["projects", projectId, "eval-runs", "results", runId, status, completed] as const,
};

/* ---------- Datasets ---------- */

export function useEvalDatasets(projectId: string) {
  return useQuery({
    queryKey: evalKeys.datasets(projectId),
    queryFn: () => evalDatasetsApi.list(projectId),
  });
}

export function useCreateEvalDataset(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: EvalDatasetInput) => evalDatasetsApi.create(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: evalKeys.datasets(projectId) }),
  });
}

export function useDeleteEvalDataset(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (datasetId: string) => evalDatasetsApi.remove(projectId, datasetId),
    onSuccess: () => client.invalidateQueries({ queryKey: evalKeys.datasets(projectId) }),
  });
}

/* ---------- Cases ---------- */

export function useEvalCases(projectId: string, datasetId: string | null) {
  return useQuery({
    queryKey: evalKeys.cases(projectId, datasetId ?? ""),
    queryFn: () => evalDatasetsApi.listCases(projectId, datasetId ?? ""),
    enabled: datasetId !== null,
  });
}

/** Cases changed: refresh the case list and the dataset counts. */
function useInvalidateCases(projectId: string, datasetId: string) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: evalKeys.cases(projectId, datasetId) }),
      client.invalidateQueries({ queryKey: evalKeys.datasets(projectId), exact: true }),
    ]);
}

export function useCreateEvalCase(projectId: string, datasetId: string) {
  const invalidate = useInvalidateCases(projectId, datasetId);
  return useMutation({
    mutationFn: (input: EvalCaseInput) => evalDatasetsApi.createCase(projectId, datasetId, input),
    onSuccess: invalidate,
  });
}

export function useUpdateEvalCase(projectId: string, datasetId: string) {
  const invalidate = useInvalidateCases(projectId, datasetId);
  return useMutation({
    mutationFn: ({ caseId, input }: { caseId: string; input: EvalCaseInput }) =>
      evalDatasetsApi.updateCase(projectId, datasetId, caseId, input),
    onSuccess: invalidate,
  });
}

export function useDeleteEvalCase(projectId: string, datasetId: string) {
  const invalidate = useInvalidateCases(projectId, datasetId);
  return useMutation({
    mutationFn: (caseId: string) => evalDatasetsApi.removeCase(projectId, datasetId, caseId),
    onSuccess: invalidate,
  });
}

export function useImportEvalCases(projectId: string, datasetId: string) {
  const invalidate = useInvalidateCases(projectId, datasetId);
  return useMutation({
    mutationFn: (input: EvalImportInput) =>
      evalDatasetsApi.importCases(projectId, datasetId, input),
    onSuccess: invalidate,
  });
}

export function useExportEvalDataset(projectId: string) {
  return useMutation({
    mutationFn: (datasetId: string) => evalDatasetsApi.exportCases(projectId, datasetId),
  });
}

/* ---------- Runs ---------- */

export interface PollOptions {
  /** Override the poll interval (tests). */
  pollMs?: number;
}

export function useEvalRuns(
  projectId: string,
  datasetId: string | null,
  { pollMs = EVAL_POLL_INTERVAL_MS }: PollOptions = {},
) {
  return useQuery({
    queryKey: evalKeys.runs(projectId, datasetId ?? ""),
    queryFn: () => evalRunsApi.list(projectId, datasetId ?? undefined),
    enabled: datasetId !== null,
    refetchInterval: (query) =>
      (query.state.data ?? []).some((run) => isActiveEvalRun(run.status)) ? pollMs : false,
  });
}

export function useEvalRun(
  projectId: string,
  runId: string | null,
  { pollMs = EVAL_POLL_INTERVAL_MS }: PollOptions = {},
) {
  return useQuery({
    queryKey: evalKeys.run(projectId, runId ?? ""),
    queryFn: () => evalRunsApi.get(projectId, runId ?? ""),
    enabled: runId !== null,
    refetchInterval: (query) => evalRunRefetchInterval(query.state.data, pollMs),
  });
}

/**
 * Per-case results. Keyed on the run's status and progress so new results are
 * fetched as cases complete (and once more when the run finishes).
 */
export function useEvalResults(projectId: string, run: EvalRun | undefined) {
  return useQuery({
    queryKey: evalKeys.results(projectId, run?.id ?? "", run?.status ?? "", run?.completed ?? 0),
    queryFn: () => evalRunsApi.results(projectId, run?.id ?? ""),
    enabled: run !== undefined,
    placeholderData: keepPreviousData,
  });
}

export function useCreateEvalRun(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: EvalRunCreateInput) => evalRunsApi.create(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: evalKeys.runsRoot(projectId) }),
  });
}

export function useRerunFailedEvalRun(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (runId: string) => evalRunsApi.rerunFailed(projectId, runId),
    onSuccess: () => client.invalidateQueries({ queryKey: evalKeys.runsRoot(projectId) }),
  });
}

export function useCancelEvalRun(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (runId: string) => evalRunsApi.cancel(projectId, runId),
    onSuccess: (run) => {
      client.setQueryData(evalKeys.run(projectId, run.id), run);
      return client.invalidateQueries({ queryKey: evalKeys.runsRoot(projectId) });
    },
  });
}
