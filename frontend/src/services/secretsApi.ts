/** Project secrets (Contract S). Values are write-only: no endpoint ever returns them. */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type { Secret, SecretCreateInput, SecretUpdateInput } from "@/types/api";

const secretsPath = (projectId: string) => `/projects/${projectId}/secrets`;

export const secretsApi = {
  list: (projectId: string) => requestList<Secret>(secretsPath(projectId)),
  create: (projectId: string, body: SecretCreateInput) =>
    request<Secret>(secretsPath(projectId), { method: "POST", body }),
  update: (projectId: string, secretId: string, body: SecretUpdateInput) =>
    request<Secret>(`${secretsPath(projectId)}/${secretId}`, { method: "PATCH", body }),
  remove: (projectId: string, secretId: string) =>
    request<void>(`${secretsPath(projectId)}/${secretId}`, { method: "DELETE" }),
};
