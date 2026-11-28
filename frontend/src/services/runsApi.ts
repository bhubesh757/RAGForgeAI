/** Run history, detail, event and cancellation endpoints. */

import { request } from "@/services/http";
import type { ListResponse, Run, RunDetail, RunEvent, RunSource, RunSummary } from "@/types/api";

const runsPath = (projectId: string) => `/projects/${projectId}/runs`;

export interface RunListFilter {
  flowId?: string;
  source?: RunSource;
}

export const runsApi = {
  list: (projectId: string, filter: RunListFilter = {}) =>
    request<ListResponse<RunSummary>>(runsPath(projectId), {
      query: { flow_id: filter.flowId, source: filter.source },
    }),
  get: (projectId: string, runId: string) => request<RunDetail>(`${runsPath(projectId)}/${runId}`),
  events: (projectId: string, runId: string, after?: number) =>
    request<ListResponse<RunEvent>>(`${runsPath(projectId)}/${runId}/events`, {
      query: { after },
    }),
  cancel: (projectId: string, runId: string) =>
    request<Run>(`${runsPath(projectId)}/${runId}/cancel`, { method: "POST" }),
};

/** Path of the SSE stream for a run (relative to the API base). */
export const runStreamPath = (projectId: string, runId: string) =>
  `${runsPath(projectId)}/${runId}/stream`;
