/**
 * Live code-pipeline run over SSE (contract P). The stream is a POST, so it is read with
 * `fetch` + `SseParser` (the token travels in the Authorization header, never in the URL).
 */

import { ApiError, apiUrl, authHeaders, NETWORK_ERROR_STATUS, toApiError } from "@/services/http";
import { pipelineRunStreamPath } from "@/services/pipelinesApi";
import { SseParser, type SseMessage } from "@/services/sseParser";
import type { PipelineEvent, PipelineRunInput, PipelineRunResult } from "@/types/pipelines";

export interface PipelineStreamError {
  code: string;
  message: string;
}

export interface PipelineStreamHandlers {
  /** `node_started` / `node_finished` / `node_failed`. */
  onEvent: (event: PipelineEvent) => void;
  /** Final result (the stream ends after it). */
  onResult: (result: PipelineRunResult) => void;
  /** Server-reported error event, or the stream ended without a result. */
  onError: (error: PipelineStreamError) => void;
}

const NODE_EVENTS: ReadonlySet<string> = new Set(["node_started", "node_finished", "node_failed"]);

/** Route one SSE message to the handlers. Returns true when the run is over. */
export function dispatchPipelineMessage(
  message: SseMessage,
  handlers: PipelineStreamHandlers,
): boolean {
  let payload: unknown;
  try {
    payload = JSON.parse(message.data);
  } catch {
    return false; // keep-alives and malformed frames are ignored
  }
  if (NODE_EVENTS.has(message.event)) {
    handlers.onEvent(payload as PipelineEvent);
    return false;
  }
  if (message.event === "result") {
    handlers.onResult(payload as PipelineRunResult);
    return true;
  }
  if (message.event === "error") {
    const body = payload as Partial<PipelineStreamError>;
    handlers.onError({
      code: body.code ?? "pipeline_error",
      message: body.message ?? "The pipeline run failed.",
    });
    return true;
  }
  return false;
}

/**
 * Start a streamed run and resolve when it is over. Non-2xx responses and network failures
 * reject with an `ApiError`; aborting via `signal` rejects with the fetch `AbortError`.
 */
export async function streamPipelineRun(
  projectId: string,
  body: PipelineRunInput,
  handlers: PipelineStreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(apiUrl(pipelineRunStreamPath(projectId)), {
      method: "POST",
      headers: {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
        ...authHeaders(),
      },
      body: JSON.stringify(body),
      signal,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError({
      status: NETWORK_ERROR_STATUS,
      code: "network_error",
      message: "Could not reach the RAGForge API. Check that the backend is running.",
    });
  }
  if (!response.ok) throw await toApiError(response);
  if (!response.body) throw new Error("Pipeline stream returned no body.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parser = new SseParser();
  for (;;) {
    const { value, done } = await reader.read();
    const messages = done
      ? parser.push("\n\n")
      : parser.push(decoder.decode(value, { stream: true }));
    for (const message of messages) {
      if (dispatchPipelineMessage(message, handlers)) {
        if (!done) await reader.cancel().catch(() => undefined);
        return;
      }
    }
    if (done) break;
  }
  handlers.onError({
    code: "stream_ended",
    message: "The stream ended before the pipeline finished.",
  });
}
