/** Personal LLM key queries/mutations. Changes also affect every project's provider status. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { llmKeysApi } from "@/services/llmKeysApi";
import type { LlmKeyCreateInput, LlmKeyUpdateInput } from "@/types/api";

function useInvalidateLlmKeys() {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.llmKeys }),
      client.invalidateQueries({
        predicate: (q) => q.queryKey[0] === "projects" && q.queryKey[2] === "providers",
      }),
    ]);
}

export function useLlmKeys() {
  return useQuery({ queryKey: queryKeys.llmKeys, queryFn: llmKeysApi.list });
}

export function useCreateLlmKey() {
  const invalidate = useInvalidateLlmKeys();
  return useMutation({
    mutationFn: (input: LlmKeyCreateInput) => llmKeysApi.create(input),
    onSuccess: invalidate,
  });
}

export function useUpdateLlmKey() {
  const invalidate = useInvalidateLlmKeys();
  return useMutation({
    mutationFn: ({ id, input }: { id: string; input: LlmKeyUpdateInput }) =>
      llmKeysApi.update(id, input),
    onSuccess: invalidate,
  });
}

export function useDeleteLlmKey() {
  const invalidate = useInvalidateLlmKeys();
  return useMutation({
    mutationFn: (keyId: string) => llmKeysApi.remove(keyId),
    onSuccess: invalidate,
  });
}
