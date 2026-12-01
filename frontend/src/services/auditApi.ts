/** Project audit log (Contract K). */

import { request } from "@/services/http";
import type { AuditEvent } from "@/types/sources";

export const auditApi = {
  list: (projectId: string, limit: number) =>
    request<{ items: AuditEvent[] }>(`/projects/${projectId}/audit-events`, { query: { limit } }),
};
