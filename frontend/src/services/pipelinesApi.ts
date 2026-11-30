/** Code pipelines (contract P). */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type { Flow } from "@/types/api";
import type {
  CodePipeline,
  CompileResponse,
  PipelineCreateInput,
  PipelinePreset,
  PipelineRunInput,
  PipelineRunResult,
  PipelineSpec,
  PipelineUpdateInput,
} from "@/types/pipelines";

const pipelinesPath = (projectId: string) => `/projects/${projectId}/pipelines`;

export const pipelineRunStreamPath = (projectId: string) =>
  `/projects/${projectId}/pipeline-runs/stream`;

export const pipelinesApi = {
  presets: () => requestList<PipelinePreset>("/pipeline-presets"),
  compile: (spec: PipelineSpec, title?: string) =>
    request<CompileResponse>("/pipelines/compile", {
      method: "POST",
      body: { spec, ...(title ? { title } : {}) },
    }),
  list: (projectId: string) => requestList<CodePipeline>(pipelinesPath(projectId)),
  get: (projectId: string, id: string) =>
    request<CodePipeline>(`${pipelinesPath(projectId)}/${id}`),
  create: (projectId: string, body: PipelineCreateInput) =>
    request<CodePipeline>(pipelinesPath(projectId), { method: "POST", body }),
  update: (projectId: string, id: string, body: PipelineUpdateInput) =>
    request<CodePipeline>(`${pipelinesPath(projectId)}/${id}`, { method: "PATCH", body }),
  remove: (projectId: string, id: string) =>
    request<void>(`${pipelinesPath(projectId)}/${id}`, { method: "DELETE" }),
  run: (projectId: string, body: PipelineRunInput) =>
    request<PipelineRunResult>(`/projects/${projectId}/pipeline-runs`, { method: "POST", body }),
  /** Wrap a saved pipeline in a deployable flow (Input → KB → Code pipeline → Output, v1). */
  toFlow: (projectId: string, id: string, name?: string) =>
    request<Flow>(`${pipelinesPath(projectId)}/${id}/flow`, {
      method: "POST",
      body: name ? { name } : {},
    }),
};
