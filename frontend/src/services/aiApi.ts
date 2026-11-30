/** AI builder + copilot (contract A). */

import { request } from "@/services/http";
import type {
  AiStatus,
  CopilotMessage,
  CopilotResponse,
  GenerateCodeInput,
  GenerateCodeResult,
  GenerateFlowInput,
  GenerateFlowResult,
  GeneratePipelineInput,
  GeneratePipelineResult,
} from "@/types/ai";

const aiPath = (projectId: string) => `/projects/${projectId}/ai`;

export const aiApi = {
  status: (projectId: string) => request<AiStatus>(`${aiPath(projectId)}/status`),
  generateFlow: (projectId: string, body: GenerateFlowInput) =>
    request<GenerateFlowResult>(`${aiPath(projectId)}/flows/generate`, { method: "POST", body }),
  generatePipeline: (projectId: string, body: GeneratePipelineInput) =>
    request<GeneratePipelineResult>(`${aiPath(projectId)}/pipelines/generate`, {
      method: "POST",
      body,
    }),
  generateCode: (projectId: string, body: GenerateCodeInput) =>
    request<GenerateCodeResult>(`${aiPath(projectId)}/code/generate`, { method: "POST", body }),
  copilot: (projectId: string, messages: CopilotMessage[]) =>
    request<CopilotResponse>(`${aiPath(projectId)}/copilot`, {
      method: "POST",
      body: { messages },
    }),
};
