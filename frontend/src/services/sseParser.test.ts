import { describe, expect, it } from "vitest";

import { SseParser } from "@/services/sseParser";

describe("SseParser", () => {
  it("parses id/event/data messages split across chunks", () => {
    const parser = new SseParser();
    expect(parser.push("id: 1\nevent: run.started\nda")).toEqual([]);
    expect(parser.push('ta: {"a":1}\n\n')).toEqual([
      { id: "1", event: "run.started", data: '{"a":1}' },
    ]);
  });

  it("ignores keep-alive comments and joins multi-line data", () => {
    const parser = new SseParser();
    const messages = parser.push(": keep-alive\n\ndata: line1\ndata: line2\n\n");
    expect(messages).toEqual([{ id: null, event: "message", data: "line1\nline2" }]);
  });

  it("handles CRLF, including a CR split from its LF across chunks", () => {
    const parser = new SseParser();
    expect(parser.push("data: x\r")).toEqual([]);
    expect(parser.push("\n\r\n")).toEqual([{ id: null, event: "message", data: "x" }]);
  });
});
