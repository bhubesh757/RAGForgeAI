/** Deployment queries/mutations. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { deploymentsApi } from "@/services/deploymentsApi";
import type { DeploymentCreateInput, DeploymentUpdateInput } from "@/types/api";

export function useDeployments(projectId: string) {
  return useQuery({
    queryKey: queryKeys.deployments(projectId),
    queryFn: () => deploymentsApi.list(projectId),
  });
}

export function useCreateDeployment(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: DeploymentCreateInput) => deploymentsApi.create(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.deployments(projectId) }),
  });
}

export function useUpdateDeployment(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: string; input: DeploymentUpdateInput }) =>
      deploymentsApi.update(projectId, id, input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.deployments(projectId) }),
  });
}

export function useDeleteDeployment(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (deploymentId: string) => deploymentsApi.remove(projectId, deploymentId),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.deployments(projectId) }),
  });
}
