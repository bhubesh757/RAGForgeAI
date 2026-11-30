/** Pure run-state reducer: maps pipeline stream events to per-node status for the live flow. */

import type { PipelineEvent, PipelineRunResult, StageSummary } from "@/types/pipelines";

export type NodeStatus = "idle" | "running" | "done" | "failed";

export interface NodeRunState {
  status: NodeStatus;
  /** Duration of the latest execution. */
  durationMs: number | null;
  /** Summary of the latest execution (stages inside the rewrite loop can run several times). */
  summary: StageSummary | null;
  error: string | null;
  /** How many times the node started in this run. */
  runs: number;
}

export type RunPhase = "idle" | "running" | "succeeded" | "failed" | "cancelled";

export interface RunState {
  phase: RunPhase;
  nodes: Record<string, NodeRunState>;
  result: PipelineRunResult | null;
  error: string | null;
}

export type RunAction =
  | { type: "start" }
  | { type: "event"; event: PipelineEvent }
  | { type: "result"; result: PipelineRunResult }
  | { type: "error"; message: string }
  | { type: "cancel" }
  | { type: "reset" };

export const START_NODE = "__start__";
export const END_NODE = "__end__";

export const initialRunState: RunState = { phase: "idle", nodes: {}, result: null, error: null };

const emptyNode: NodeRunState = {
  status: "idle",
  durationMs: null,
  summary: null,
  error: null,
  runs: 0,
};

function patchNode(state: RunState, id: string, patch: Partial<NodeRunState>): RunState {
  const current = state.nodes[id] ?? emptyNode;
  return { ...state, nodes: { ...state.nodes, [id]: { ...current, ...patch } } };
}

/** Status of a node (idle when it has not run). */
export function nodeState(state: RunState, id: string): NodeRunState {
  return state.nodes[id] ?? emptyNode;
}

export function runReducer(state: RunState, action: RunAction): RunState {
  switch (action.type) {
    case "reset":
      return initialRunState;
    case "start":
      return {
        phase: "running",
        nodes: { [START_NODE]: { ...emptyNode, status: "done", runs: 1 } },
        result: null,
        error: null,
      };
    case "event": {
      const { event } = action;
      const current = nodeState(state, event.node);
      if (event.type === "node_started") {
        return patchNode(state, event.node, {
          status: "running",
          error: null,
          runs: current.runs + 1,
        });
      }
      if (event.type === "node_finished") {
        return patchNode(state, event.node, {
          status: "done",
          durationMs: event.duration_ms,
          summary: event.summary,
        });
      }
      return patchNode(state, event.node, { status: "failed", error: event.error });
    }
    case "result": {
      const next = patchNode(state, END_NODE, { status: "done", runs: 1 });
      return { ...next, phase: "succeeded", result: action.result, error: null };
    }
    case "error":
      return { ...stopRunning(state, "failed"), phase: "failed", error: action.message };
    case "cancel":
      return { ...stopRunning(state, "idle"), phase: "cancelled" };
  }
}

/** Nodes still marked running when the run stops are set to `status`. */
function stopRunning(state: RunState, status: NodeStatus): RunState {
  const nodes: Record<string, NodeRunState> = {};
  for (const [id, node] of Object.entries(state.nodes)) {
    nodes[id] = node.status === "running" ? { ...node, status } : node;
  }
  return { ...state, nodes };
}

/** Short, screen-reader friendly description of the run (for the aria-live region). */
export function describeRun(state: RunState, labels: Record<string, string> = {}): string {
  switch (state.phase) {
    case "idle":
      return "";
    case "running": {
      const running = Object.entries(state.nodes)
        .filter(([, n]) => n.status === "running")
        .map(([id]) => labels[id] ?? id);
      return running.length > 0 ? `Running: ${running.join(", ")}` : "Running pipeline…";
    }
    case "succeeded":
      return "Pipeline finished.";
    case "failed":
      return `Pipeline failed: ${state.error ?? "unknown error"}`;
    case "cancelled":
      return "Run stopped.";
  }
}
