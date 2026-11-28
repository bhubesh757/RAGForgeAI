import { describe, expect, it } from "vitest";

import {
  applyRunEvent,
  emptyRunState,
  isTerminalRunStatus,
  runStateFromDetail,
} from "@/features/runs/runTrace";
import { makeEvent, makeRunDetail } from "@/test/fixtures";

describe("run trace reducer", () => {
  it("tracks run and node lifecycle, logs, errors and durations", () => {
    let state = emptyRunState();
    state = applyRunEvent(state, makeEvent(1, "run.started"));
    state = applyRunEvent(state, makeEvent(2, "node.started", { node_id: "llm_1" }));
    state = applyRunEvent(
      state,
      makeEvent(3, "node.log", {
        node_id: "llm_1",
        payload: { level: "info", message: "calling provider" },
      }),
    );
    state = applyRunEvent(
      state,
      makeEvent(4, "node.failed", {
        node_id: "llm_1",
        error: { code: "provider_error", message: "boom" },
        metrics: { duration_ms: 12 },
      }),
    );
    state = applyRunEvent(state, makeEvent(5, "node.skipped", { node_id: "output_1" }));
    state = applyRunEvent(
      state,
      makeEvent(6, "run.failed", { error: { code: "node_failed", message: "llm_1 failed" } }),
    );

    expect(state.status).toBe("failed");
    expect(state.error?.code).toBe("node_failed");
    expect(state.nodes.llm_1).toMatchObject({
      status: "failed",
      durationMs: 12,
      error: { code: "provider_error" },
    });
    expect(state.nodes.llm_1.logs).toEqual([
      { ts: "2026-11-28T12:00:00Z", level: "info", message: "calling provider" },
    ]);
    expect(state.nodes.output_1.status).toBe("skipped");
    expect(isTerminalRunStatus(state.status)).toBe(true);
  });

  it("ignores replayed events (idempotent on reconnect)", () => {
    const once = applyRunEvent(
      emptyRunState(),
      makeEvent(1, "node.log", { node_id: "n", payload: { level: "info", message: "x" } }),
    );
    const twice = applyRunEvent(
      once,
      makeEvent(1, "node.log", { node_id: "n", payload: { level: "info", message: "x" } }),
    );
    expect(twice).toBe(once);
  });

  it("ignores malformed log payloads", () => {
    const state = applyRunEvent(
      emptyRunState(),
      makeEvent(1, "node.log", { node_id: "n", payload: { text: "?" } }),
    );
    expect(state.nodes.n.logs).toEqual([]);
  });

  it("builds state from a persisted run detail", () => {
    const state = runStateFromDetail(makeRunDetail());
    expect(state.status).toBe("succeeded");
    expect(state.nodes.input_1).toMatchObject({ status: "succeeded", durationMs: 3 });
    expect(isTerminalRunStatus("running")).toBe(false);
  });
});
