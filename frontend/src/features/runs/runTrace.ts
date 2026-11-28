/**
 * Pure reducer that folds ordered run events into a live trace view model
 * (run status plus per-node status, error, duration and logs).
 */

import type {
  NodeLog,
  NodeLogPayload,
  NodeRunStatus,
  RunDetail,
  RunError,
  RunEvent,
  RunEventType,
  RunMetrics,
  RunStatus,
} from "@/types/api";

export interface LiveNodeState {
  status: NodeRunStatus;
  error: RunError | null;
  durationMs: number | null;
  logs: NodeLog[];
}

export interface LiveRunState {
  status: RunStatus;
  error: RunError | null;
  metrics: RunMetrics | null;
  nodes: Record<string, LiveNodeState>;
  lastSequence: number;
}

const RUN_STATUS_BY_EVENT: Partial<Record<RunEventType, RunStatus>> = {
  "run.queued": "queued",
  "run.started": "running",
  "run.succeeded": "succeeded",
  "run.failed": "failed",
  "run.cancelled": "cancelled",
};

const NODE_STATUS_BY_EVENT: Partial<Record<RunEventType, NodeRunStatus>> = {
  "node.started": "running",
  "node.succeeded": "succeeded",
  "node.failed": "failed",
  "node.skipped": "skipped",
  "node.cancelled": "cancelled",
};

const TERMINAL_RUN_STATUSES: ReadonlySet<RunStatus> = new Set(["succeeded", "failed", "cancelled"]);

/** Whether a run status is final. */
export function isTerminalRunStatus(status: RunStatus): boolean {
  return TERMINAL_RUN_STATUSES.has(status);
}

/** Empty state for a run that has not produced any events yet. */
export function emptyRunState(status: RunStatus = "queued"): LiveRunState {
  return { status, error: null, metrics: null, nodes: {}, lastSequence: 0 };
}

/** State reconstructed from a persisted run detail (authoritative after completion). */
export function runStateFromDetail(detail: RunDetail): LiveRunState {
  const nodes: Record<string, LiveNodeState> = {};
  for (const nodeRun of detail.node_runs) {
    nodes[nodeRun.node_id] = {
      status: nodeRun.status,
      error: nodeRun.error,
      durationMs: nodeRun.duration_ms,
      logs: nodeRun.logs,
    };
  }
  return {
    status: detail.status,
    error: detail.error,
    metrics: detail.metrics,
    nodes,
    lastSequence: 0,
  };
}

function isLogPayload(payload: unknown): payload is NodeLogPayload {
  return (
    typeof payload === "object" &&
    payload !== null &&
    typeof (payload as NodeLogPayload).level === "string" &&
    typeof (payload as NodeLogPayload).message === "string"
  );
}

/** Apply one event. Events at or below `lastSequence` are ignored (idempotent replay). */
export function applyRunEvent(state: LiveRunState, event: RunEvent): LiveRunState {
  if (event.sequence <= state.lastSequence) return state;
  const next: LiveRunState = { ...state, lastSequence: event.sequence };

  const runStatus = RUN_STATUS_BY_EVENT[event.type];
  if (runStatus) {
    next.status = runStatus;
    if (event.error) next.error = event.error;
    if (event.metrics) next.metrics = event.metrics;
    return next;
  }

  if (!event.node_id) return next;
  const previous = state.nodes[event.node_id] ?? {
    status: "pending",
    error: null,
    durationMs: null,
    logs: [],
  };
  const node: LiveNodeState = { ...previous };

  if (event.type === "node.log") {
    if (isLogPayload(event.payload)) {
      node.logs = [
        ...previous.logs,
        { ts: event.timestamp, level: event.payload.level, message: event.payload.message },
      ];
    }
  } else {
    const nodeStatus = NODE_STATUS_BY_EVENT[event.type];
    if (nodeStatus) node.status = nodeStatus;
    if (event.error) node.error = event.error;
    if (event.metrics?.duration_ms !== undefined && event.metrics.duration_ms !== null) {
      node.durationMs = event.metrics.duration_ms;
    }
  }
  next.nodes = { ...state.nodes, [event.node_id]: node };
  return next;
}
