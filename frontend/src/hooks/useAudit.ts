/** Project audit log (Contract K). */

import { useQuery } from "@tanstack/react-query";

import { AUDIT_EVENTS_LIMIT } from "@/config/constants";
import { queryKeys } from "@/hooks/queryKeys";
import { auditApi } from "@/services/auditApi";

export function useAuditEvents(projectId: string) {
  return useQuery({
    queryKey: queryKeys.auditEvents(projectId),
    queryFn: () => auditApi.list(projectId, AUDIT_EVENTS_LIMIT),
    select: (r) => r.items,
    // A 404 means this server has no audit route; do not retry it.
    retry: false,
  });
}
