/** Playground session and message endpoints. */

import { request } from "@/services/http";
import type {
  AskInput,
  AskResponse,
  FeedbackRating,
  ListResponse,
  PlaygroundMessage,
  PlaygroundSession,
  PlaygroundSessionInput,
} from "@/types/api";

const sessionsPath = (projectId: string) => `/projects/${projectId}/playground/sessions`;
const messagesPath = (projectId: string, sessionId: string) =>
  `${sessionsPath(projectId)}/${sessionId}/messages`;

export const playgroundApi = {
  listSessions: (projectId: string) =>
    request<ListResponse<PlaygroundSession>>(sessionsPath(projectId)),
  createSession: (projectId: string, body: PlaygroundSessionInput) =>
    request<PlaygroundSession>(sessionsPath(projectId), { method: "POST", body }),
  deleteSession: (projectId: string, sessionId: string) =>
    request<void>(`${sessionsPath(projectId)}/${sessionId}`, { method: "DELETE" }),
  listMessages: (projectId: string, sessionId: string) =>
    request<ListResponse<PlaygroundMessage>>(messagesPath(projectId, sessionId)),
  ask: (projectId: string, sessionId: string, body: AskInput) =>
    request<AskResponse>(messagesPath(projectId, sessionId), { method: "POST", body }),
  feedback: (projectId: string, sessionId: string, messageId: string, rating: FeedbackRating) =>
    request<PlaygroundMessage>(`${messagesPath(projectId, sessionId)}/${messageId}/feedback`, {
      method: "POST",
      body: { rating },
    }),
  clear: (projectId: string, sessionId: string) =>
    request<void>(messagesPath(projectId, sessionId), { method: "DELETE" }),
};
