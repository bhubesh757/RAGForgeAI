/** Monitoring dashboard queries, auto-refreshed every 30 seconds. */

import { useQuery } from "@tanstack/react-query";

import { monitoringApi } from "@/services/monitoringApi";
import type { MonitoringFilter, MonitoringWindow } from "@/types/monitoring";

export const MONITORING_REFRESH_MS = 30_000;

const key = (projectId: string, ...rest: unknown[]) =>
  ["projects", projectId, "monitoring", ...rest] as const;

export function useMonitoringSummary(projectId: string, filter: MonitoringFilter) {
  return useQuery({
    queryKey: key(projectId, "summary", filter.window, filter.source ?? "all"),
    queryFn: () => monitoringApi.summary(projectId, filter),
    refetchInterval: MONITORING_REFRESH_MS,
    placeholderData: (previous) => previous,
  });
}

export function useMonitoringFailures(projectId: string, window: MonitoringWindow) {
  return useQuery({
    queryKey: key(projectId, "failures", window),
    queryFn: () => monitoringApi.failures(projectId, window),
    refetchInterval: MONITORING_REFRESH_MS,
    select: (r) => r.items,
    placeholderData: (previous) => previous,
  });
}
