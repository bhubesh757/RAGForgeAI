/** Project secret queries/mutations. Changing secrets also changes provider credential status. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { secretsApi } from "@/services/secretsApi";
import type { SecretCreateInput, SecretUpdateInput } from "@/types/api";

function useInvalidateSecrets(projectId: string) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.secrets(projectId) }),
      client.invalidateQueries({ queryKey: queryKeys.projectProviders(projectId) }),
    ]);
}

export function useSecrets(projectId: string) {
  return useQuery({
    queryKey: queryKeys.secrets(projectId),
    queryFn: () => secretsApi.list(projectId),
  });
}

export function useCreateSecret(projectId: string) {
  const invalidate = useInvalidateSecrets(projectId);
  return useMutation({
    mutationFn: (input: SecretCreateInput) => secretsApi.create(projectId, input),
    onSuccess: invalidate,
  });
}

export function useUpdateSecret(projectId: string) {
  const invalidate = useInvalidateSecrets(projectId);
  return useMutation({
    mutationFn: ({ id, input }: { id: string; input: SecretUpdateInput }) =>
      secretsApi.update(projectId, id, input),
    onSuccess: invalidate,
  });
}

export function useDeleteSecret(projectId: string) {
  const invalidate = useInvalidateSecrets(projectId);
  return useMutation({
    mutationFn: (secretId: string) => secretsApi.remove(projectId, secretId),
    onSuccess: invalidate,
  });
}
