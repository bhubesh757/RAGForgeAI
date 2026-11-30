import { describe, expect, it } from "vitest";

import {
  baselineSpec,
  contextOverlap,
  groundednessTone,
  splitCitations,
} from "@/features/pipelines/compare";
import {
  describeRun,
  END_NODE,
  initialRunState,
  nodeState,
  runReducer,
  START_NODE,
  type RunAction,
  type RunState,
} from "@/features/pipelines/runState";
import { clampSpecNumber } from "@/features/pipelines/specBounds";
import {
  cragTopology,
  defaultSpec,
  naiveTopology,
  presets,
  runResult,
} from "@/features/pipelines/testFixtures";
import {
  COLUMN_GAP,
  LOOP_SOURCE_HANDLE,
  LOOP_TARGET_HANDLE,
  ROW_GAP,
  STAGE_NODE,
  TERMINAL_NODE,
  TERMINAL_OFFSET_Y,
  toFlowElements,
} from "@/features/pipelines/topology";
import type { ContextDocument } from "@/types/pipelines";

const reduce = (actions: RunAction[], state: RunState = initialRunState) =>
  actions.reduce(runReducer, state);

describe("toFlowElements", () => {
  it("positions nodes from the layout grid and types terminals as pills", () => {
    const { nodes } = toFlowElements(cragTopology);
    const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
    expect(byId.retrieve_vector?.position).toEqual({ x: 2 * COLUMN_GAP, y: 0 });
    expect(byId.retrieve_keyword?.position).toEqual({ x: 2 * COLUMN_GAP, y: ROW_GAP });
    expect(byId.rewrite_query?.position).toEqual({ x: 5 * COLUMN_GAP, y: ROW_GAP });
    expect(byId.__start__?.position).toEqual({ x: 0, y: TERMINAL_OFFSET_Y });
    expect(byId.__start__?.type).toBe(TERMINAL_NODE);
    expect(byId.generate?.type).toBe(STAGE_NODE);
    expect(nodes.every((n) => n.draggable === false)).toBe(true);
    expect(byId.generate?.data.run.status).toBe("idle");
  });

  it("dashes conditional edges with their label and animates the rewrite loop back-edges", () => {
    const { edges } = toFlowElements(cragTopology);
    const byId = Object.fromEntries(edges.map((e) => [e.id, e]));

    const cont = byId["grade_documents->generate"];
    expect(cont?.label).toBe("continue");
    expect(cont?.style?.strokeDasharray).toBe("6 4");
    expect(byId["grade_documents->rewrite_query"]?.label).toBe("rewrite");

    const loop = byId["rewrite_query->retrieve_vector"];
    expect(loop?.animated).toBe(true);
    expect(loop?.type).toBe("smoothstep");
    expect(loop?.sourceHandle).toBe(LOOP_SOURCE_HANDLE);
    expect(loop?.targetHandle).toBe(LOOP_TARGET_HANDLE);

    const plain = byId["fuse_rrf->grade_documents"];
    expect(plain?.animated).toBe(false);
    expect(plain?.style?.strokeDasharray).toBeUndefined();
    expect(plain?.label).toBeUndefined();
    expect(plain?.sourceHandle).toBeUndefined();
  });

  it("reflects run status, selection and active edges", () => {
    const run = reduce([
      { type: "start" },
      { type: "event", event: { type: "node_started", node: "analyze_query" } },
      {
        type: "event",
        event: { type: "node_finished", node: "analyze_query", duration_ms: 3, summary: {} },
      },
      { type: "event", event: { type: "node_started", node: "retrieve_vector" } },
    ]);
    const { nodes, edges } = toFlowElements(naiveTopology, run, "generate");
    const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
    expect(byId.analyze_query?.data.run).toMatchObject({ status: "done", durationMs: 3 });
    expect(byId.retrieve_vector?.data.run.status).toBe("running");
    expect(byId.generate?.data.selected).toBe(true);
    const active = edges.find((e) => e.id === "analyze_query->retrieve_vector");
    expect(active?.animated).toBe(true);
    expect(active?.style?.stroke).toBe("var(--primary)");
    expect(edges.find((e) => e.id === "__start__->analyze_query")?.style?.stroke).toBe(
      "var(--success)",
    );
  });
});

describe("runReducer", () => {
  it("tracks started / finished / failed nodes and the final result", () => {
    let state = reduce([
      { type: "start" },
      { type: "event", event: { type: "node_started", node: "retrieve_vector" } },
    ]);
    expect(state.phase).toBe("running");
    expect(nodeState(state, START_NODE).status).toBe("done");
    expect(nodeState(state, "retrieve_vector")).toMatchObject({ status: "running", runs: 1 });

    state = reduce(
      [
        {
          type: "event",
          event: {
            type: "node_finished",
            node: "retrieve_vector",
            duration_ms: 12.5,
            summary: { vector_hits: [4] },
          },
        },
        // The rewrite loop runs retrieval again.
        { type: "event", event: { type: "node_started", node: "retrieve_vector" } },
      ],
      state,
    );
    expect(nodeState(state, "retrieve_vector")).toMatchObject({
      status: "running",
      runs: 2,
      summary: { vector_hits: [4] },
    });

    state = reduce([{ type: "result", result: runResult }], state);
    expect(state.phase).toBe("succeeded");
    expect(state.result).toBe(runResult);
    expect(nodeState(state, END_NODE).status).toBe("done");
  });

  it("marks failures and stops running nodes on error / cancel", () => {
    const failed = reduce([
      { type: "start" },
      { type: "event", event: { type: "node_started", node: "generate" } },
      { type: "event", event: { type: "node_failed", node: "generate", error: "TimeoutError" } },
      { type: "error", message: "LLM timed out" },
    ]);
    expect(nodeState(failed, "generate")).toMatchObject({
      status: "failed",
      error: "TimeoutError",
    });
    expect(failed).toMatchObject({ phase: "failed", error: "LLM timed out" });
    expect(describeRun(failed)).toBe("Pipeline failed: LLM timed out");

    const cancelled = reduce([
      { type: "start" },
      { type: "event", event: { type: "node_started", node: "rerank" } },
      { type: "cancel" },
    ]);
    expect(cancelled.phase).toBe("cancelled");
    expect(nodeState(cancelled, "rerank").status).toBe("idle");
    expect(reduce([{ type: "reset" }], cancelled)).toEqual(initialRunState);
  });

  it("describes the running stages by label", () => {
    const state = reduce([
      { type: "start" },
      { type: "event", event: { type: "node_started", node: "rerank" } },
    ]);
    expect(describeRun(state, { rerank: "Rerank" })).toBe("Running: Rerank");
  });
});

describe("compare helpers", () => {
  const doc = (id: string): ContextDocument => ({
    chunk_id: id,
    document_name: "a.pdf",
    chunk_index: 0,
    score: 0.5,
    found_by: ["vector"],
    excerpt: "",
  });

  it("computes context overlap", () => {
    const overlap = contextOverlap([doc("1"), doc("2"), doc("3")], [doc("2"), doc("4")]);
    expect(overlap.shared.map((d) => d.chunk_id)).toEqual(["2"]);
    expect(overlap.onlyA.map((d) => d.chunk_id)).toEqual(["1", "3"]);
    expect(overlap.onlyB.map((d) => d.chunk_id)).toEqual(["4"]);
    expect(overlap.jaccard).toBeCloseTo(0.25);
    expect(contextOverlap([], []).jaccard).toBe(1);
  });

  it("builds the baseline from the naive preset with the current LLM settings", () => {
    const current = { ...presets[1]!.spec, model: "gemini-x", max_tokens: 2048, top_k: 8 };
    expect(baselineSpec(presets, current)).toEqual({
      ...defaultSpec,
      model: "gemini-x",
      max_tokens: 2048,
      top_k: 8,
    });
    expect(baselineSpec([], current)).toBeNull();
  });

  it("splits citations and picks groundedness tones", () => {
    expect(splitCitations("A [1] and [12].")).toEqual([
      { kind: "text", text: "A " },
      { kind: "cite", label: 1 },
      { kind: "text", text: " and " },
      { kind: "cite", label: 12 },
      { kind: "text", text: "." },
    ]);
    expect(groundednessTone(0.6)).toBe("success");
    expect(groundednessTone(0.59)).toBe("warning");
  });

  it("clamps spec numbers to backend bounds", () => {
    expect(clampSpecNumber("top_k", 50)).toBe(20);
    expect(clampSpecNumber("max_tokens", 10)).toBe(64);
    expect(clampSpecNumber("score_threshold", Number.NaN)).toBe(-1);
  });
});
