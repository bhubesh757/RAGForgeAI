/** MCP: RAGForge-as-server connection info and external MCP server registry (Contract D). */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type {
  McpCallInput,
  McpCallResponse,
  McpConnection,
  McpRefreshResponse,
  McpServer,
  McpServerCreateInput,
  McpServerUpdateInput,
} from "@/types/api";

const serversPath = (projectId: string) => `/projects/${projectId}/mcp-servers`;

export const mcpApi = {
  connection: (projectId: string) =>
    request<McpConnection>(`/projects/${projectId}/mcp/connection`),
  listServers: (projectId: string) => requestList<McpServer>(serversPath(projectId)),
  createServer: (projectId: string, body: McpServerCreateInput) =>
    request<McpServer>(serversPath(projectId), { method: "POST", body }),
  updateServer: (projectId: string, serverId: string, body: McpServerUpdateInput) =>
    request<McpServer>(`${serversPath(projectId)}/${serverId}`, { method: "PATCH", body }),
  removeServer: (projectId: string, serverId: string) =>
    request<void>(`${serversPath(projectId)}/${serverId}`, { method: "DELETE" }),
  refreshTools: (projectId: string, serverId: string) =>
    request<McpRefreshResponse>(`${serversPath(projectId)}/${serverId}/refresh`, {
      method: "POST",
    }),
  callTool: (projectId: string, serverId: string, body: McpCallInput) =>
    request<McpCallResponse>(`${serversPath(projectId)}/${serverId}/call`, {
      method: "POST",
      body,
    }),
};
