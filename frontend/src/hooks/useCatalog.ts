/** Global catalogs: node types and providers (rarely change, cached long). */

import { useQuery } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { nodeTypesApi } from "@/services/flowsApi";
import { providersApi } from "@/services/providersApi";

const CATALOG_STALE_TIME_MS = 5 * 60 * 1000;

export function useNodeTypes() {
  return useQuery({
    queryKey: queryKeys.nodeTypes,
    queryFn: nodeTypesApi.list,
    select: (r) => r.items,
    staleTime: CATALOG_STALE_TIME_MS,
  });
}

export function useEmbeddingProviders() {
  return useQuery({
    queryKey: queryKeys.embeddingProviders,
    queryFn: providersApi.embedding,
    select: (r) => r.items,
    staleTime: CATALOG_STALE_TIME_MS,
  });
}

export function useLlmProviders() {
  return useQuery({
    queryKey: queryKeys.llmProviders,
    queryFn: providersApi.llm,
    select: (r) => r.items,
    staleTime: CATALOG_STALE_TIME_MS,
  });
}

/** Providers with per-project credential status (`configured` reflects project secrets). */
export function useProjectProviders(projectId: string) {
  return useQuery({
    queryKey: queryKeys.projectProviders(projectId),
    queryFn: () => providersApi.forProject(projectId),
    enabled: projectId !== "",
  });
}
