/** Playground sessions, messages, asking and feedback. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { PENDING_MESSAGE_POLL_INTERVAL_MS } from "@/config/constants";
import { queryKeys } from "@/hooks/queryKeys";
import { playgroundApi } from "@/services/playgroundApi";
import type { AskInput, FeedbackRating, PlaygroundSessionInput } from "@/types/api";

export function useSessions(projectId: string) {
  return useQuery({
    queryKey: queryKeys.sessions(projectId),
    queryFn: () => playgroundApi.listSessions(projectId),
    select: (r) => r.items,
  });
}

export function useCreateSession(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: PlaygroundSessionInput) => playgroundApi.createSession(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.sessions(projectId) }),
  });
}

export function useDeleteSession(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => playgroundApi.deleteSession(projectId, sessionId),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.sessions(projectId) }),
  });
}

/**
 * Messages of a session. While an assistant message is pending the list is
 * polled as a fallback; the live run stream (see `useLiveRunTrace`) also
 * triggers a refetch when the run completes.
 */
export function useMessages(projectId: string, sessionId: string | null) {
  return useQuery({
    queryKey: queryKeys.messages(projectId, sessionId ?? ""),
    queryFn: () => playgroundApi.listMessages(projectId, sessionId ?? ""),
    select: (r) => r.items,
    enabled: sessionId !== null,
    refetchInterval: (query) =>
      query.state.data?.items.some((m) => m.status === "pending")
        ? PENDING_MESSAGE_POLL_INTERVAL_MS
        : false,
  });
}

/** Ask a question; the session is chosen per call so a just-created session works immediately. */
export function useAsk(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ sessionId, input }: { sessionId: string; input: AskInput }) =>
      playgroundApi.ask(projectId, sessionId, input),
    onSuccess: (_, { sessionId }) =>
      client.invalidateQueries({ queryKey: queryKeys.messages(projectId, sessionId) }),
  });
}

export function useFeedback(projectId: string, sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ messageId, rating }: { messageId: string; rating: FeedbackRating }) =>
      playgroundApi.feedback(projectId, sessionId, messageId, rating),
    onSuccess: () =>
      client.invalidateQueries({ queryKey: queryKeys.messages(projectId, sessionId) }),
  });
}

export function useClearSession(projectId: string, sessionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => playgroundApi.clear(projectId, sessionId),
    onSuccess: () =>
      client.invalidateQueries({ queryKey: queryKeys.messages(projectId, sessionId) }),
  });
}
