/** Node type, flow, flow version and flow run endpoints. */

import { request } from "@/services/http";
import type {
  Flow,
  FlowCreateInput,
  FlowGraph,
  FlowSummary,
  FlowUpdateInput,
  FlowVersion,
  ListResponse,
  NodeDefinition,
  Run,
  RunCreateInput,
  ValidationResponse,
} from "@/types/api";

const flowsPath = (projectId: string) => `/projects/${projectId}/flows`;
const flowPath = (projectId: string, flowId: string) => `${flowsPath(projectId)}/${flowId}`;

export const nodeTypesApi = {
  list: () => request<ListResponse<NodeDefinition>>("/node-types"),
};

export const flowsApi = {
  list: (projectId: string) => request<ListResponse<FlowSummary>>(flowsPath(projectId)),
  get: (projectId: string, flowId: string) => request<Flow>(flowPath(projectId, flowId)),
  create: (projectId: string, body: FlowCreateInput) =>
    request<Flow>(flowsPath(projectId), { method: "POST", body }),
  update: (projectId: string, flowId: string, body: FlowUpdateInput) =>
    request<Flow>(flowPath(projectId, flowId), { method: "PUT", body }),
  remove: (projectId: string, flowId: string) =>
    request<void>(flowPath(projectId, flowId), { method: "DELETE" }),
  validate: (projectId: string, flowId: string, graph?: FlowGraph) =>
    request<ValidationResponse>(`${flowPath(projectId, flowId)}/validate`, {
      method: "POST",
      body: graph ? { graph } : {},
    }),
  listVersions: (projectId: string, flowId: string) =>
    request<ListResponse<FlowVersion>>(`${flowPath(projectId, flowId)}/versions`),
  createVersion: (projectId: string, flowId: string, note?: string) =>
    request<FlowVersion>(`${flowPath(projectId, flowId)}/versions`, {
      method: "POST",
      body: note ? { note } : {},
    }),
  restoreVersion: (projectId: string, flowId: string, version: number) =>
    request<Flow>(`${flowPath(projectId, flowId)}/versions/${version}/restore`, { method: "POST" }),
  run: (projectId: string, flowId: string, body: RunCreateInput) =>
    request<Run>(`${flowPath(projectId, flowId)}/runs`, { method: "POST", body }),
};
