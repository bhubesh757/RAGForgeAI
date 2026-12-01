/** Project API key queries/mutations. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { apiKeysApi } from "@/services/apiKeysApi";
import type { ApiKeyCreateInput } from "@/types/api";

export function useApiKeys(projectId: string) {
  return useQuery({
    queryKey: queryKeys.apiKeys(projectId),
    queryFn: () => apiKeysApi.list(projectId),
  });
}

export function useCreateApiKey(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: ApiKeyCreateInput) => apiKeysApi.create(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.apiKeys(projectId) }),
  });
}

export function useRevokeApiKey(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (keyId: string) => apiKeysApi.revoke(projectId, keyId),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.apiKeys(projectId) }),
  });
}

export function useUpdateApiKeyRateLimit(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, rateLimit }: { id: string; rateLimit: number | null }) =>
      apiKeysApi.updateRateLimit(projectId, id, rateLimit),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.apiKeys(projectId) }),
  });
}
