/** Flow deployments (Contract D). */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type { Deployment, DeploymentCreateInput, DeploymentUpdateInput } from "@/types/api";

const deploymentsPath = (projectId: string) => `/projects/${projectId}/deployments`;

export const deploymentsApi = {
  list: (projectId: string) => requestList<Deployment>(deploymentsPath(projectId)),
  create: (projectId: string, body: DeploymentCreateInput) =>
    request<Deployment>(deploymentsPath(projectId), { method: "POST", body }),
  update: (projectId: string, deploymentId: string, body: DeploymentUpdateInput) =>
    request<Deployment>(`${deploymentsPath(projectId)}/${deploymentId}`, {
      method: "PATCH",
      body,
    }),
  remove: (projectId: string, deploymentId: string) =>
    request<void>(`${deploymentsPath(projectId)}/${deploymentId}`, { method: "DELETE" }),
};
