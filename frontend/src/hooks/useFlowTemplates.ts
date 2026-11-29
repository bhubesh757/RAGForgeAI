/** Flow template gallery and create-from-template. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { flowTemplatesApi } from "@/services/flowTemplatesApi";
import type { FlowFromTemplateInput } from "@/types/api";

const TEMPLATES_STALE_TIME_MS = 5 * 60 * 1000;

export function useFlowTemplates(enabled = true) {
  return useQuery({
    queryKey: queryKeys.flowTemplates,
    queryFn: flowTemplatesApi.list,
    staleTime: TEMPLATES_STALE_TIME_MS,
    enabled,
  });
}

export function useCreateFlowFromTemplate(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: FlowFromTemplateInput) => flowTemplatesApi.createFlow(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.flows(projectId) }),
  });
}
