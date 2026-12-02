/**
 * Public chat endpoints (`/public/chat/{public_id}`, Contract P). These calls are anonymous:
 * they never send the signed-in user's token, so the page behaves the same for every visitor.
 */

import { ApiError, apiUrl, NETWORK_ERROR_STATUS, toApiError } from "@/services/http";
import type { ChatReply, PublicChatConfig, PublicConversation } from "@/types/share";

const chatPath = (publicId: string) => `/public/chat/${encodeURIComponent(publicId)}`;

async function publicRequest<T>(
  path: string,
  init: { method?: "GET" | "POST"; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      method: init.method ?? "GET",
      headers,
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      signal: init.signal,
      credentials: "omit",
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError({
      status: NETWORK_ERROR_STATUS,
      code: "network_error",
      message: "Could not reach the assistant. Check your connection and try again.",
    });
  }
  if (!response.ok) throw await toApiError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const publicChatApi = {
  config: (publicId: string, signal?: AbortSignal) =>
    publicRequest<PublicChatConfig>(chatPath(publicId), { signal }),
  send: (publicId: string, message: string, conversationId: string | null, signal?: AbortSignal) =>
    publicRequest<ChatReply>(`${chatPath(publicId)}/messages`, {
      method: "POST",
      body: conversationId ? { message, conversation_id: conversationId } : { message },
      signal,
    }),
  feedback: (publicId: string, messageId: string, rating: 1 | -1) =>
    publicRequest<void>(`${chatPath(publicId)}/messages/${messageId}/feedback`, {
      method: "POST",
      body: { rating },
    }),
  conversation: (publicId: string, conversationId: string) =>
    publicRequest<PublicConversation>(`${chatPath(publicId)}/conversations/${conversationId}`),
};
