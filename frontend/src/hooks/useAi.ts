/** AI status, generators, copilot and proposal application. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/queryKeys";
import { aiApi } from "@/services/aiApi";
import { deploymentsApi } from "@/services/deploymentsApi";
import { flowsApi } from "@/services/flowsApi";
import { knowledgeBasesApi } from "@/services/knowledgeBasesApi";
import { pipelinesApi } from "@/services/pipelinesApi";
import { secretsApi } from "@/services/secretsApi";
import type {
  CopilotMessage,
  CopilotProposal,
  GenerateCodeInput,
  GenerateFlowInput,
} from "@/types/ai";

export const aiKeys = {
  status: (projectId: string) => ["projects", projectId, "ai", "status"] as const,
  pipelines: (projectId: string) => ["projects", projectId, "pipelines"] as const,
  presets: ["pipeline-presets"] as const,
};

export function useAiStatus(projectId: string, enabled = true) {
  return useQuery({
    queryKey: aiKeys.status(projectId),
    queryFn: () => aiApi.status(projectId),
    enabled,
    staleTime: 60_000,
  });
}

export function usePipelinePresets(enabled = true) {
  return useQuery({
    queryKey: aiKeys.presets,
    queryFn: () => pipelinesApi.presets(),
    enabled,
  });
}

export function useCopilot(projectId: string) {
  return useMutation({
    mutationFn: (messages: CopilotMessage[]) => aiApi.copilot(projectId, messages.slice(-20)),
  });
}

export function useGenerateFlow(projectId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: GenerateFlowInput) => aiApi.generateFlow(projectId, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.flows(projectId) }),
  });
}

export function useGenerateCode(projectId: string) {
  return useMutation({
    mutationFn: (body: GenerateCodeInput) => aiApi.generateCode(projectId, body),
  });
}

export interface ApplyInput {
  proposal: CopilotProposal;
  /** Only for create_secret; goes solely to the secrets endpoint. */
  secretValue?: string;
}

export interface ApplyResult {
  /** Route to open after applying, if any. */
  navigateTo?: string;
  invokeUrl?: string;
  message: string;
}

/** Execute an accepted proposal through the regular API clients. */
export function useApplyProposal(projectId: string) {
  const qc = useQueryClient();
  const base = `/projects/${projectId}`;
  return useMutation({
    mutationFn: async ({ proposal, secretValue }: ApplyInput): Promise<ApplyResult> => {
      switch (proposal.kind) {
        case "create_flow": {
          const flow = await flowsApi.create(projectId, proposal.payload);
          void qc.invalidateQueries({ queryKey: queryKeys.flows(projectId) });
          return {
            navigateTo: `${base}/flows/${flow.id}`,
            message: `Created flow “${flow.name}”.`,
          };
        }
        case "create_pipeline": {
          const p = await pipelinesApi.create(projectId, proposal.payload);
          void qc.invalidateQueries({ queryKey: aiKeys.pipelines(projectId) });
          return { navigateTo: `${base}/pipelines`, message: `Created pipeline “${p.name}”.` };
        }
        case "create_knowledge_base": {
          const kb = await knowledgeBasesApi.create(projectId, proposal.payload);
          void qc.invalidateQueries({ queryKey: queryKeys.knowledgeBases(projectId) });
          return {
            navigateTo: `${base}/knowledge-bases/${kb.id}`,
            message: `Created knowledge base “${kb.name}”.`,
          };
        }
        case "create_deployment": {
          const d = await deploymentsApi.create(projectId, proposal.payload);
          void qc.invalidateQueries({ queryKey: queryKeys.deployments(projectId) });
          return { invokeUrl: d.invoke_url, message: `Deployed “${d.name}”.` };
        }
        case "create_secret": {
          if (!secretValue) throw new Error("Enter the secret value first.");
          await secretsApi.create(projectId, {
            name: proposal.payload.name,
            description: proposal.payload.description,
            value: secretValue,
          });
          void qc.invalidateQueries({ queryKey: queryKeys.secrets(projectId) });
          return { message: `Saved secret ${proposal.payload.name}.` };
        }
        case "navigate":
          return {
            navigateTo: proposal.payload.path,
            message: `Opened ${proposal.payload.label}.`,
          };
      }
    },
  });
}
