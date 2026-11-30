import { describe, expect, it, vi } from "vitest";

import { runResult, sseResponse } from "@/features/pipelines/testFixtures";
import { ApiError } from "@/services/http";
import { streamPipelineRun, type PipelineStreamHandlers } from "@/services/pipelineStream";
import { tokenStorage } from "@/services/tokenStorage";
import { apiError } from "@/test/utils";

function handlers() {
  return {
    onEvent: vi.fn<PipelineStreamHandlers["onEvent"]>(),
    onResult: vi.fn<PipelineStreamHandlers["onResult"]>(),
    onError: vi.fn<PipelineStreamHandlers["onError"]>(),
  };
}

describe("streamPipelineRun", () => {
  it("POSTs the body with auth and dispatches node events then the result", async () => {
    tokenStorage.set("tok");
    const fetchMock = vi.fn(async () =>
      sseResponse([
        { event: "node_started", data: { type: "node_started", node: "analyze_query" } },
        {
          event: "node_finished",
          data: {
            type: "node_finished",
            node: "analyze_query",
            duration_ms: 1.2,
            summary: { queries: ["q"] },
          },
        },
        { event: "node_failed", data: { type: "node_failed", node: "rerank", error: "X" } },
        { event: "result", data: runResult },
      ]),
    );
    vi.stubGlobal("fetch", fetchMock);
    const h = handlers();

    await streamPipelineRun("p1", { question: "Q?", knowledge_base_id: "kb1" }, h);

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/projects\/p1\/pipeline-runs\/stream$/);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ question: "Q?", knowledge_base_id: "kb1" });
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer tok");
    expect(h.onEvent.mock.calls.map((c) => c[0].type)).toEqual([
      "node_started",
      "node_finished",
      "node_failed",
    ]);
    expect(h.onEvent.mock.calls[1]?.[0]).toMatchObject({ summary: { queries: ["q"] } });
    expect(h.onResult).toHaveBeenCalledWith(runResult);
    expect(h.onError).not.toHaveBeenCalled();
    tokenStorage.set(null);
  });

  it("reports server error events", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        sseResponse([{ event: "error", data: { code: "llm_error", message: "Quota exceeded" } }]),
      ),
    );
    const h = handlers();
    await streamPipelineRun("p1", { question: "Q?" }, h);
    expect(h.onError).toHaveBeenCalledWith({ code: "llm_error", message: "Quota exceeded" });
    expect(h.onResult).not.toHaveBeenCalled();
  });

  it("reports a stream that ends without a result", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        sseResponse([{ event: "node_started", data: { type: "node_started", node: "a" } }]),
      ),
    );
    const h = handlers();
    await streamPipelineRun("p1", { question: "Q?" }, h);
    expect(h.onError).toHaveBeenCalledWith(expect.objectContaining({ code: "stream_ended" }));
  });

  it("rejects non-2xx responses with an ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => apiError(404, "not_found", "Knowledge base not found.")),
    );
    const error = await streamPipelineRun("p1", { question: "Q?" }, handlers()).catch(
      (e: unknown) => e,
    );
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, message: "Knowledge base not found." });
  });
});
