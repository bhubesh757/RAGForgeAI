/** Owner endpoints for a deployment's share config and conversations (Contract P). */

import { request } from "@/services/http";
import type { ConversationDetail, ConversationPage, Share, ShareUpdateInput } from "@/types/share";

const deploymentPath = (projectId: string, deploymentId: string) =>
  `/projects/${projectId}/deployments/${deploymentId}`;

export const shareApi = {
  get: (projectId: string, deploymentId: string) =>
    request<Share>(`${deploymentPath(projectId, deploymentId)}/share`),
  update: (projectId: string, deploymentId: string, body: ShareUpdateInput) =>
    request<Share>(`${deploymentPath(projectId, deploymentId)}/share`, { method: "PUT", body }),
  rotate: (projectId: string, deploymentId: string) =>
    request<Share>(`${deploymentPath(projectId, deploymentId)}/share/rotate`, { method: "POST" }),
  conversations: (projectId: string, deploymentId: string, limit: number, offset: number) =>
    request<ConversationPage>(`${deploymentPath(projectId, deploymentId)}/conversations`, {
      query: { limit, offset },
    }),
  conversation: (projectId: string, deploymentId: string, conversationId: string) =>
    request<ConversationDetail>(
      `${deploymentPath(projectId, deploymentId)}/conversations/${conversationId}`,
    ),
  deleteConversation: (projectId: string, deploymentId: string, conversationId: string) =>
    request<void>(`${deploymentPath(projectId, deploymentId)}/conversations/${conversationId}`, {
      method: "DELETE",
    }),
};
