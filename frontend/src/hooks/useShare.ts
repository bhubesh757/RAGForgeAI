/** Share settings and conversation transcripts of one deployment (Contract P). */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { ApiError } from "@/services/http";
import { shareApi } from "@/services/shareApi";
import type { Share, ShareUpdateInput } from "@/types/share";

/** Error code returned by `GET /share` before the first save. */
export const SHARE_NOT_CONFIGURED = "share_not_configured";

/**
 * The deployment's share config, or `null` when it has never been saved
 * (404 `share_not_configured`): the UI then shows defaults and the first save creates it.
 */
export function useShare(projectId: string, deploymentId: string) {
  return useQuery({
    queryKey: queryKeys.share(projectId, deploymentId),
    queryFn: async (): Promise<Share | null> => {
      try {
        return await shareApi.get(projectId, deploymentId);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
  });
}

export function useUpdateShare(projectId: string, deploymentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: ShareUpdateInput) => shareApi.update(projectId, deploymentId, input),
    onSuccess: (share) => {
      client.setQueryData(queryKeys.share(projectId, deploymentId), share);
      return client.invalidateQueries({ queryKey: queryKeys.overview(projectId) });
    },
  });
}

export function useRotateShare(projectId: string, deploymentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => shareApi.rotate(projectId, deploymentId),
    onSuccess: (share) => client.setQueryData(queryKeys.share(projectId, deploymentId), share),
  });
}

export function useConversations(
  projectId: string,
  deploymentId: string,
  limit: number,
  offset: number,
) {
  return useQuery({
    queryKey: [...queryKeys.conversations(projectId, deploymentId), limit, offset],
    queryFn: () => shareApi.conversations(projectId, deploymentId, limit, offset),
  });
}

export function useConversation(
  projectId: string,
  deploymentId: string,
  conversationId: string | null,
) {
  return useQuery({
    queryKey: queryKeys.conversation(projectId, deploymentId, conversationId ?? ""),
    queryFn: () => shareApi.conversation(projectId, deploymentId, conversationId ?? ""),
    enabled: conversationId !== null,
  });
}

export function useDeleteConversation(projectId: string, deploymentId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (conversationId: string) =>
      shareApi.deleteConversation(projectId, deploymentId, conversationId),
    onSuccess: () =>
      client.invalidateQueries({ queryKey: queryKeys.conversations(projectId, deploymentId) }),
  });
}
