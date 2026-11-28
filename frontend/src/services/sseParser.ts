/**
 * Incremental parser for the `text/event-stream` wire format.
 * Handles `id:`, `event:`, `data:` (multi-line), comments and CRLF line endings.
 */

export interface SseMessage {
  id: string | null;
  event: string;
  data: string;
}

/** Stateful parser: feed decoded text chunks, receive complete messages. */
export class SseParser {
  private buffer = "";
  private id: string | null = null;
  private event = "";
  private dataLines: string[] = [];

  /** Append a chunk of text and return every message completed by it. */
  push(chunk: string): SseMessage[] {
    this.buffer += chunk;
    const messages: SseMessage[] = [];
    let newline = this.findLineEnd();
    while (newline !== -1) {
      const line = this.buffer.slice(0, newline.index);
      this.buffer = this.buffer.slice(newline.index + newline.length);
      const message = this.processLine(line);
      if (message) messages.push(message);
      newline = this.findLineEnd();
    }
    return messages;
  }

  private findLineEnd(): { index: number; length: number } | -1 {
    const match = /\r\n|\r|\n/.exec(this.buffer);
    if (!match) return -1;
    // A lone trailing "\r" may be the first half of "\r\n"; wait for more input.
    if (match[0] === "\r" && match.index === this.buffer.length - 1) return -1;
    return { index: match.index, length: match[0].length };
  }

  private processLine(line: string): SseMessage | null {
    if (line === "") return this.dispatch();
    if (line.startsWith(":")) return null;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "data") this.dataLines.push(value);
    else if (field === "event") this.event = value;
    else if (field === "id") this.id = value;
    return null;
  }

  private dispatch(): SseMessage | null {
    if (this.dataLines.length === 0) {
      this.event = "";
      return null;
    }
    const message: SseMessage = {
      id: this.id,
      event: this.event || "message",
      data: this.dataLines.join("\n"),
    };
    this.event = "";
    this.dataLines = [];
    return message;
  }
}
