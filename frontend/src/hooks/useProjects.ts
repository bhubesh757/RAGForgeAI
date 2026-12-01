/** Project queries and mutations. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { projectsApi } from "@/services/projectsApi";
import type { ProjectInput } from "@/types/api";

export function useProjects() {
  return useQuery({
    queryKey: queryKeys.projects,
    queryFn: projectsApi.list,
    select: (r) => r.items,
  });
}

export function useProject(projectId: string) {
  return useQuery({
    queryKey: queryKeys.project(projectId),
    queryFn: () => projectsApi.get(projectId),
  });
}

export function useProjectOverview(projectId: string) {
  return useQuery({
    queryKey: queryKeys.overview(projectId),
    queryFn: () => projectsApi.overview(projectId),
  });
}

export function useCreateProject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: ProjectInput) => projectsApi.create(input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.projects }),
  });
}

export function useUpdateProject(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: Partial<ProjectInput>) => projectsApi.update(projectId, input),
    onSuccess: (project) => {
      client.setQueryData(queryKeys.project(projectId), project);
      return client.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useDeleteProject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (projectId: string) => projectsApi.remove(projectId),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.projects }),
  });
}

/** v0.5: one-click sample project (idempotent per organization). */
export function useCreateSampleProject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => projectsApi.createSample(),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.projects }),
  });
}
