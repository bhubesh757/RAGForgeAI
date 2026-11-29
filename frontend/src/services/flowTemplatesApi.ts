/** Flow templates (Contract T). */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type { Flow, FlowFromTemplateInput, FlowTemplate } from "@/types/api";

export const flowTemplatesApi = {
  list: () => requestList<FlowTemplate>("/flow-templates"),
  createFlow: (projectId: string, body: FlowFromTemplateInput) =>
    request<Flow>(`/projects/${projectId}/flows/from-template`, { method: "POST", body }),
};
