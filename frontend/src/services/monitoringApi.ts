/** Monitoring endpoints (summary and recent failures). */

import { request } from "@/services/http";
import type {
  MonitoringFailure,
  MonitoringFilter,
  MonitoringSummary,
  MonitoringWindow,
} from "@/types/monitoring";

const basePath = (projectId: string) => `/projects/${projectId}/monitoring`;

export const monitoringApi = {
  summary: (projectId: string, filter: MonitoringFilter) =>
    request<MonitoringSummary>(`${basePath(projectId)}/summary`, {
      query: { window: filter.window, source: filter.source },
    }),
  failures: (projectId: string, window: MonitoringWindow, limit = 20) =>
    request<{ items: MonitoringFailure[] }>(`${basePath(projectId)}/failures`, {
      query: { window, limit },
    }),
};
