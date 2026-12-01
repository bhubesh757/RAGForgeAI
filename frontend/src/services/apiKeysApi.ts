/** Project API keys (Contract D). The full token is only returned by `create`. */

import { request } from "@/services/http";
import { requestList } from "@/services/list";
import type { ApiKey, ApiKeyCreated, ApiKeyCreateInput } from "@/types/api";

const keysPath = (projectId: string) => `/projects/${projectId}/api-keys`;

export const apiKeysApi = {
  list: (projectId: string) => requestList<ApiKey>(keysPath(projectId)),
  create: (projectId: string, body: ApiKeyCreateInput) =>
    request<ApiKeyCreated>(keysPath(projectId), { method: "POST", body }),
  updateRateLimit: (projectId: string, keyId: string, rateLimitPerMinute: number | null) =>
    request<ApiKey>(`${keysPath(projectId)}/${keyId}`, {
      method: "PATCH",
      body: { rate_limit_per_minute: rateLimitPerMinute },
    }),
  revoke: (projectId: string, keyId: string) =>
    request<void>(`${keysPath(projectId)}/${keyId}`, { method: "DELETE" }),
};
