/** Website sources of a knowledge base (Contract S). Polls while any source is syncing. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { SOURCE_POLL_INTERVAL_MS } from "@/config/constants";
import { queryKeys } from "@/hooks/queryKeys";
import { sourcesApi } from "@/services/sourcesApi";
import type { KbSource, KbSourceCreateInput } from "@/types/sources";

/** Whether any source is still syncing (drives polling). */
export function hasSyncingSources(sources: KbSource[] | undefined): boolean {
  return (sources ?? []).some((source) => source.status === "syncing");
}

export function useSources(projectId: string, kbId: string) {
  return useQuery({
    queryKey: queryKeys.sources(projectId, kbId),
    queryFn: () => sourcesApi.list(projectId, kbId),
    refetchInterval: (query) =>
      hasSyncingSources(query.state.data) ? SOURCE_POLL_INTERVAL_MS : false,
  });
}

/** Sources and documents change together, so both lists are refreshed. */
function useInvalidateSources(projectId: string, kbId: string) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.sources(projectId, kbId) }),
      client.invalidateQueries({ queryKey: queryKeys.documents(projectId, kbId) }),
      client.invalidateQueries({ queryKey: queryKeys.knowledgeBase(projectId, kbId) }),
    ]);
}

export function useCreateSource(projectId: string, kbId: string) {
  const invalidate = useInvalidateSources(projectId, kbId);
  return useMutation({
    mutationFn: (input: KbSourceCreateInput) => sourcesApi.create(projectId, kbId, input),
    onSuccess: invalidate,
  });
}

export function useSyncSource(projectId: string, kbId: string) {
  const invalidate = useInvalidateSources(projectId, kbId);
  return useMutation({
    mutationFn: (sourceId: string) => sourcesApi.sync(projectId, kbId, sourceId),
    onSuccess: invalidate,
  });
}

export function useDeleteSource(projectId: string, kbId: string) {
  const invalidate = useInvalidateSources(projectId, kbId);
  return useMutation({
    mutationFn: (sourceId: string) => sourcesApi.remove(projectId, kbId, sourceId),
    onSuccess: invalidate,
  });
}
