/**
 * Follows a run's SSE stream using `fetch` (so the token travels in the
 * Authorization header, never in the URL), resuming from the last received
 * sequence with exponential backoff when the connection drops.
 */

import {
  RUN_STREAM_MAX_RECONNECTS,
  RUN_STREAM_RECONNECT_BASE_DELAY_MS,
  RUN_STREAM_RECONNECT_MAX_DELAY_MS,
} from "@/config/constants";
import { apiUrl, authHeaders, toApiError } from "@/services/http";
import { runStreamPath } from "@/services/runsApi";
import { SseParser } from "@/services/sseParser";
import type { RunEvent, RunEventType } from "@/types/api";

export const TERMINAL_RUN_EVENTS: ReadonlySet<RunEventType> = new Set([
  "run.succeeded",
  "run.failed",
  "run.cancelled",
]);

export type StreamConnectionState =
  "connecting" | "open" | "reconnecting" | "closed" | "interrupted";

export interface RunStreamHandlers {
  onEvent: (event: RunEvent) => void;
  onStateChange: (state: StreamConnectionState, detail?: string) => void;
}

export interface RunStreamOptions {
  projectId: string;
  runId: string;
  /** Resume after this sequence (0 = from the start). */
  after?: number;
  maxReconnects?: number;
  /** Injectable for tests. */
  wait?: (ms: number) => Promise<void>;
}

const defaultWait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** Backoff delay for the n-th reconnection attempt (1-based). */
export function reconnectDelay(attempt: number): number {
  return Math.min(
    RUN_STREAM_RECONNECT_BASE_DELAY_MS * 2 ** (attempt - 1),
    RUN_STREAM_RECONNECT_MAX_DELAY_MS,
  );
}

/**
 * Open the stream. Returns a function that stops following it.
 * Events are delivered in sequence order without duplicates.
 */
export function followRunStream(
  options: RunStreamOptions,
  handlers: RunStreamHandlers,
): () => void {
  const controller = new AbortController();
  const maxReconnects = options.maxReconnects ?? RUN_STREAM_MAX_RECONNECTS;
  const wait = options.wait ?? defaultWait;
  let lastSequence = options.after ?? 0;
  let attempt = 0;

  const deliver = (event: RunEvent): boolean => {
    if (event.sequence <= lastSequence) return false;
    lastSequence = event.sequence;
    handlers.onEvent(event);
    return TERMINAL_RUN_EVENTS.has(event.type);
  };

  /** Read one connection to its end. Resolves true when a terminal event was seen. */
  const readOnce = async (): Promise<boolean> => {
    const url = apiUrl(runStreamPath(options.projectId, options.runId), {
      after: lastSequence || undefined,
    });
    const headers: Record<string, string> = { Accept: "text/event-stream", ...authHeaders() };
    if (lastSequence) headers["Last-Event-ID"] = String(lastSequence);
    const response = await fetch(url, { headers, signal: controller.signal });
    if (!response.ok) throw await toApiError(response);
    if (!response.body) throw new Error("Run stream returned no body.");
    handlers.onStateChange("open");
    attempt = 0;

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const parser = new SseParser();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return false;
      for (const message of parser.push(decoder.decode(value, { stream: true }))) {
        const event = JSON.parse(message.data) as RunEvent;
        if (deliver(event)) {
          await reader.cancel();
          return true;
        }
      }
    }
  };

  const run = async () => {
    handlers.onStateChange("connecting");
    for (;;) {
      try {
        if (await readOnce()) {
          handlers.onStateChange("closed");
          return;
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        const status = (error as { status?: number }).status;
        // Client errors (auth, not found) will not fix themselves on retry.
        if (status !== undefined && status >= 400 && status < 500) {
          handlers.onStateChange("interrupted", (error as Error).message);
          return;
        }
      }
      if (controller.signal.aborted) return;
      attempt += 1;
      if (attempt > maxReconnects) {
        handlers.onStateChange(
          "interrupted",
          "Lost connection to the run stream. Refresh to load the latest state.",
        );
        return;
      }
      handlers.onStateChange("reconnecting");
      await wait(reconnectDelay(attempt));
      if (controller.signal.aborted) return;
    }
  };

  void run();
  return () => controller.abort();
}
