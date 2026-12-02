/** Visitor-facing wording for public chat failures (never internal details). */

import { ApiError, NETWORK_ERROR_STATUS } from "@/services/http";

export type ChatFailure =
  | { kind: "unavailable" }
  | { kind: "conversation_reset"; message: string }
  | { kind: "retry"; message: string };

function retryAfterSeconds(error: ApiError): number | null {
  const value = error.details?.retry_after_seconds;
  return typeof value === "number" && Number.isFinite(value) ? Math.max(1, Math.ceil(value)) : null;
}

/** Map an error from `POST /messages` to what the visitor should see. */
export function describeChatFailure(error: unknown): ChatFailure {
  if (error instanceof DOMException && error.name === "AbortError") {
    return {
      kind: "retry",
      message: "The assistant took too long to answer. Please try again.",
    };
  }
  if (!(error instanceof ApiError)) {
    return { kind: "retry", message: "Something went wrong. Please try again." };
  }
  if (error.status === 404) return { kind: "unavailable" };
  if (error.status === 409) {
    return {
      kind: "conversation_reset",
      message: "This conversation reached its length limit. Your next message starts a new chat.",
    };
  }
  if (error.status === 429) {
    if (error.code === "daily_cap_reached") {
      return {
        kind: "retry",
        message: "This assistant has reached its daily message limit. Please come back tomorrow.",
      };
    }
    const seconds = retryAfterSeconds(error);
    return {
      kind: "retry",
      message: seconds
        ? `You're sending messages too quickly. Try again in ${seconds} seconds.`
        : "You're sending messages too quickly. Try again in a moment.",
    };
  }
  if (error.status === 422) {
    return { kind: "retry", message: "That message can't be sent. Try a shorter question." };
  }
  if (error.status === NETWORK_ERROR_STATUS) return { kind: "retry", message: error.message };
  return { kind: "retry", message: "The assistant is unavailable right now. Please try again." };
}
