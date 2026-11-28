/** Run history, detail, cancellation and live trace (SSE) hooks. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import {
  applyRunEvent,
  emptyRunState,
  isTerminalRunStatus,
  runStateFromDetail,
  type LiveRunState,
} from "@/features/runs/runTrace";
import { queryKeys } from "@/hooks/queryKeys";
import { followRunStream, type StreamConnectionState } from "@/services/runStream";
import { runsApi, type RunListFilter } from "@/services/runsApi";
import type { RunDetail } from "@/types/api";

export function useRuns(projectId: string, filter: RunListFilter = {}) {
  return useQuery({
    queryKey: [...queryKeys.runs(projectId), filter],
    queryFn: () => runsApi.list(projectId, filter),
    select: (r) => r.items,
  });
}

export function useRunDetail(projectId: string, runId: string | null) {
  return useQuery({
    queryKey: queryKeys.run(projectId, runId ?? ""),
    queryFn: () => runsApi.get(projectId, runId ?? ""),
    enabled: runId !== null,
  });
}

export function useCancelRun(projectId: string) {
  return useMutation({ mutationFn: (runId: string) => runsApi.cancel(projectId, runId) });
}

export interface LiveRunTrace {
  /** Persisted run detail (refetched once the run finishes). */
  detail: RunDetail | undefined;
  /** Live state from events while running, or derived from `detail` when finished. */
  state: LiveRunState | null;
  connection: StreamConnectionState | null;
  connectionDetail: string | null;
  isLoading: boolean;
  error: unknown;
  refetch: () => void;
}

/**
 * Load a run and, while it is not terminal, follow its event stream. When the
 * stream reports a terminal event the detail is refetched so per-node inputs
 * and outputs come from the persisted record.
 */
export function useLiveRunTrace(projectId: string, runId: string | null): LiveRunTrace {
  const client = useQueryClient();
  const detailQuery = useRunDetail(projectId, runId);
  const [live, setLive] = useState<{ runId: string; state: LiveRunState } | null>(null);
  const [connection, setConnection] = useState<{
    runId: string;
    state: StreamConnectionState;
    detail: string | null;
  } | null>(null);

  const detail = detailQuery.data;
  const shouldStream = detail !== undefined && !isTerminalRunStatus(detail.status);

  useEffect(() => {
    if (!runId || !shouldStream) return;
    const stop = followRunStream(
      { projectId, runId },
      {
        onEvent: (event) =>
          setLive((current) => ({
            runId,
            state: applyRunEvent(current?.runId === runId ? current.state : emptyRunState(), event),
          })),
        onStateChange: (state, message) => {
          setConnection({ runId, state, detail: message ?? null });
          if (state === "closed") {
            void client.invalidateQueries({ queryKey: queryKeys.run(projectId, runId) });
            void client.invalidateQueries({ queryKey: queryKeys.runs(projectId) });
          }
        },
      },
    );
    return stop;
  }, [client, projectId, runId, shouldStream]);

  let state: LiveRunState | null = null;
  if (detail && isTerminalRunStatus(detail.status)) state = runStateFromDetail(detail);
  else if (live && live.runId === runId) state = live.state;
  else if (detail) state = runStateFromDetail(detail);

  const currentConnection = connection && connection.runId === runId ? connection : null;
  return {
    detail,
    state,
    connection: currentConnection?.state ?? null,
    connectionDetail: currentConnection?.detail ?? null,
    isLoading: detailQuery.isLoading,
    error: detailQuery.error,
    refetch: () => void detailQuery.refetch(),
  };
}
