/** MCP connection info and external MCP server queries/mutations. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { mcpApi } from "@/services/mcpApi";
import type { McpCallInput, McpServerCreateInput, McpServerUpdateInput } from "@/types/api";

export function useMcpConnection(projectId: string) {
  return useQuery({
    queryKey: queryKeys.mcpConnection(projectId),
    queryFn: () => mcpApi.connection(projectId),
  });
}

export function useMcpServers(projectId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.mcpServers(projectId),
    queryFn: () => mcpApi.listServers(projectId),
    enabled,
  });
}

function useInvalidateServers(projectId: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: queryKeys.mcpServers(projectId) });
}

export function useCreateMcpServer(projectId: string) {
  const invalidate = useInvalidateServers(projectId);
  return useMutation({
    mutationFn: (input: McpServerCreateInput) => mcpApi.createServer(projectId, input),
    onSuccess: invalidate,
  });
}

export function useUpdateMcpServer(projectId: string) {
  const invalidate = useInvalidateServers(projectId);
  return useMutation({
    mutationFn: ({ id, input }: { id: string; input: McpServerUpdateInput }) =>
      mcpApi.updateServer(projectId, id, input),
    onSuccess: invalidate,
  });
}

export function useDeleteMcpServer(projectId: string) {
  const invalidate = useInvalidateServers(projectId);
  return useMutation({
    mutationFn: (serverId: string) => mcpApi.removeServer(projectId, serverId),
    onSuccess: invalidate,
  });
}

export function useRefreshMcpTools(projectId: string) {
  const invalidate = useInvalidateServers(projectId);
  return useMutation({
    mutationFn: (serverId: string) => mcpApi.refreshTools(projectId, serverId),
    onSuccess: invalidate,
  });
}

export function useCallMcpTool(projectId: string, serverId: string) {
  return useMutation({
    mutationFn: (input: McpCallInput) => mcpApi.callTool(projectId, serverId, input),
  });
}
