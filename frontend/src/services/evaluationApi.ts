/** Evaluation datasets, cases and runs (contract E). */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type {
  EvalCase,
  EvalCaseInput,
  EvalDataset,
  EvalDatasetExport,
  EvalDatasetInput,
  EvalImportInput,
  EvalImportResult,
  EvalResult,
  EvalRun,
  EvalRunCreateInput,
} from "@/types/evaluation";

const datasetsPath = (projectId: string) => `/projects/${projectId}/eval-datasets`;
const datasetPath = (projectId: string, datasetId: string) =>
  `${datasetsPath(projectId)}/${datasetId}`;
const runsPath = (projectId: string) => `/projects/${projectId}/eval-runs`;
const runPath = (projectId: string, runId: string) => `${runsPath(projectId)}/${runId}`;

export const evalDatasetsApi = {
  list: (projectId: string) => requestList<EvalDataset>(datasetsPath(projectId)),
  get: (projectId: string, id: string) => request<EvalDataset>(datasetPath(projectId, id)),
  create: (projectId: string, body: EvalDatasetInput) =>
    request<EvalDataset>(datasetsPath(projectId), { method: "POST", body }),
  update: (projectId: string, id: string, body: Partial<EvalDatasetInput>) =>
    request<EvalDataset>(datasetPath(projectId, id), { method: "PATCH", body }),
  remove: (projectId: string, id: string) =>
    request<void>(datasetPath(projectId, id), { method: "DELETE" }),
  listCases: (projectId: string, id: string) =>
    requestList<EvalCase>(`${datasetPath(projectId, id)}/cases`),
  createCase: (projectId: string, id: string, body: EvalCaseInput) =>
    request<EvalCase>(`${datasetPath(projectId, id)}/cases`, { method: "POST", body }),
  updateCase: (projectId: string, id: string, caseId: string, body: Partial<EvalCaseInput>) =>
    request<EvalCase>(`${datasetPath(projectId, id)}/cases/${caseId}`, { method: "PATCH", body }),
  removeCase: (projectId: string, id: string, caseId: string) =>
    request<void>(`${datasetPath(projectId, id)}/cases/${caseId}`, { method: "DELETE" }),
  importCases: (projectId: string, id: string, body: EvalImportInput) =>
    request<EvalImportResult>(`${datasetPath(projectId, id)}/import`, { method: "POST", body }),
  exportCases: (projectId: string, id: string) =>
    request<EvalDatasetExport>(`${datasetPath(projectId, id)}/export`),
};

export const evalRunsApi = {
  list: async (projectId: string, datasetId?: string) => {
    const body = await request<{ items: EvalRun[] } | EvalRun[]>(runsPath(projectId), {
      query: { dataset_id: datasetId },
    });
    return Array.isArray(body) ? body : (body.items ?? []);
  },
  get: (projectId: string, runId: string) => request<EvalRun>(runPath(projectId, runId)),
  create: (projectId: string, body: EvalRunCreateInput) =>
    request<EvalRun>(runsPath(projectId), { method: "POST", body }),
  results: (projectId: string, runId: string) =>
    requestList<EvalResult>(`${runPath(projectId, runId)}/results`),
  rerunFailed: (projectId: string, runId: string) =>
    request<EvalRun>(`${runPath(projectId, runId)}/rerun-failed`, { method: "POST" }),
  cancel: (projectId: string, runId: string) =>
    request<EvalRun>(`${runPath(projectId, runId)}/cancel`, { method: "POST" }),
};
