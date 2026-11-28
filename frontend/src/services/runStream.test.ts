import { describe, expect, it, vi } from "vitest";

import { followRunStream, reconnectDelay, type StreamConnectionState } from "@/services/runStream";
import { tokenStorage } from "@/services/tokenStorage";
import { makeEvent } from "@/test/fixtures";
import { apiError } from "@/test/utils";
import type { RunEvent } from "@/types/api";

function sse(events: RunEvent[]): string {
  return events
    .map((e) => `id: ${e.sequence}\nevent: ${e.type}\ndata: ${JSON.stringify(e)}\n\n`)
    .join("");
}

function streamResponse(text: string): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(new TextEncoder().encode(text));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

async function follow(fetchImpl: ReturnType<typeof vi.fn>, after?: number) {
  vi.stubGlobal("fetch", fetchImpl);
  const events: RunEvent[] = [];
  const states: StreamConnectionState[] = [];
  const done = new Promise<void>((resolve) => {
    followRunStream(
      { projectId: "p1", runId: "r1", after, wait: () => Promise.resolve() },
      {
        onEvent: (e) => events.push(e),
        onStateChange: (s) => {
          states.push(s);
          if (s === "closed" || s === "interrupted") resolve();
        },
      },
    );
  });
  await done;
  return { events, states };
}

describe("followRunStream", () => {
  it("delivers events in order and closes on the terminal event", async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValue(
        streamResponse(
          sse([
            makeEvent(1, "run.queued"),
            makeEvent(2, "run.started"),
            makeEvent(3, "run.succeeded"),
          ]),
        ),
      );
    const { events, states } = await follow(fetchImpl);
    expect(events.map((e) => e.sequence)).toEqual([1, 2, 3]);
    expect(states).toEqual(["connecting", "open", "closed"]);
  });

  it("sends the token as a header, never in the URL", async () => {
    tokenStorage.set("secret-token");
    const fetchImpl = vi
      .fn()
      .mockResolvedValue(streamResponse(sse([makeEvent(1, "run.succeeded")])));
    await follow(fetchImpl);
    const [url, init] = fetchImpl.mock.calls[0] as [string, RequestInit];
    expect(url).not.toContain("secret-token");
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer secret-token");
  });

  it("reconnects after a drop, resuming after the last sequence without duplicates", async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(
        streamResponse(sse([makeEvent(1, "run.queued"), makeEvent(2, "run.started")])),
      )
      .mockResolvedValueOnce(
        streamResponse(sse([makeEvent(2, "run.started"), makeEvent(3, "run.failed")])),
      );
    const { events, states } = await follow(fetchImpl);
    expect(events.map((e) => e.sequence)).toEqual([1, 2, 3]);
    expect(states).toContain("reconnecting");
    const [secondUrl, secondInit] = fetchImpl.mock.calls[1] as [string, RequestInit];
    expect(secondUrl).toContain("after=2");
    expect((secondInit.headers as Record<string, string>)["Last-Event-ID"]).toBe("2");
  });

  it("reports interruption after exhausting reconnect attempts", async () => {
    const fetchImpl = vi.fn().mockRejectedValue(new TypeError("network down"));
    const { states } = await follow(fetchImpl);
    expect(states.at(-1)).toBe("interrupted");
    expect(fetchImpl).toHaveBeenCalledTimes(6); // initial + 5 reconnects
  });

  it("does not retry client errors such as 404", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(apiError(404, "not_found", "Run not found"));
    const { states } = await follow(fetchImpl);
    expect(states).toEqual(["connecting", "interrupted"]);
    expect(fetchImpl).toHaveBeenCalledOnce();
  });

  it("caps exponential backoff", () => {
    expect(reconnectDelay(1)).toBe(500);
    expect(reconnectDelay(2)).toBe(1000);
    expect(reconnectDelay(20)).toBe(8000);
  });
});
