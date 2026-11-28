/** Flow CRUD, validation, version and run mutations. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { flowsApi } from "@/services/flowsApi";
import type { FlowCreateInput, FlowGraph, FlowUpdateInput, RunCreateInput } from "@/types/api";

export function useFlows(projectId: string) {
  return useQuery({
    queryKey: queryKeys.flows(projectId),
    queryFn: () => flowsApi.list(projectId),
    select: (r) => r.items,
  });
}

export function useFlow(projectId: string, flowId: string) {
  return useQuery({
    queryKey: queryKeys.flow(projectId, flowId),
    queryFn: () => flowsApi.get(projectId, flowId),
    // The editor owns the working copy; avoid background refetches clobbering it.
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
}

export function useCreateFlow(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: FlowCreateInput) => flowsApi.create(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.flows(projectId) }),
  });
}

export function useUpdateFlow(projectId: string, flowId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: FlowUpdateInput) => flowsApi.update(projectId, flowId, input),
    onSuccess: (flow) => {
      client.setQueryData(queryKeys.flow(projectId, flowId), flow);
      return client.invalidateQueries({ queryKey: queryKeys.flows(projectId), exact: true });
    },
  });
}

export function useDeleteFlow(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (flowId: string) => flowsApi.remove(projectId, flowId),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.flows(projectId) }),
  });
}

export function useValidateFlow(projectId: string, flowId: string) {
  return useMutation({
    mutationFn: (graph: FlowGraph) => flowsApi.validate(projectId, flowId, graph),
  });
}

export function useFlowVersions(projectId: string, flowId: string, enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.flowVersions(projectId, flowId),
    queryFn: () => flowsApi.listVersions(projectId, flowId),
    select: (r) => r.items,
    enabled,
  });
}

export function useCreateFlowVersion(projectId: string, flowId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (note: string) => flowsApi.createVersion(projectId, flowId, note),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.flowVersions(projectId, flowId) }),
        client.invalidateQueries({ queryKey: queryKeys.flows(projectId), exact: true }),
      ]),
  });
}

export function useRestoreFlowVersion(projectId: string, flowId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (version: number) => flowsApi.restoreVersion(projectId, flowId, version),
    onSuccess: (flow) => client.setQueryData(queryKeys.flow(projectId, flowId), flow),
  });
}

export function useRunFlow(projectId: string, flowId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: RunCreateInput) => flowsApi.run(projectId, flowId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.runs(projectId) }),
  });
}
