import { ScrollText } from "lucide-react";

import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useAuditEvents } from "@/hooks/useAudit";
import { formatDateTime } from "@/lib/format";
import { ApiError } from "@/services/http";

/** Append-only log of sensitive actions in this project (Contract K). */
export function AuditLogSection({ projectId }: { projectId: string }) {
  const events = useAuditEvents(projectId);
  // A server without the audit route answers 404: hide the section rather than show an error.
  if (events.error instanceof ApiError && events.error.status === 404) return null;

  return (
    <section aria-labelledby="audit-title">
      <h2 id="audit-title" className="mb-1 text-base font-semibold">
        Audit log
      </h2>
      <p className="mb-3 text-xs text-muted-foreground">
        Sensitive changes such as API keys, secrets, deployments and public chat links. Entries
        cannot be edited or deleted.
      </p>
      {events.isLoading ? <LoadingState label="Loading audit log" /> : null}
      {events.error ? (
        <ErrorState error={events.error} onRetry={() => void events.refetch()} />
      ) : null}
      {events.data?.length === 0 ? (
        <EmptyState
          icon={<ScrollText />}
          title="No audit events yet"
          description="Changes to keys, secrets, deployments and sharing will appear here."
        />
      ) : null}
      {events.data && events.data.length > 0 ? (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr className="border-b border-border">
                <th className="px-4 py-2 font-medium">When</th>
                <th className="px-4 py-2 font-medium">Action</th>
                <th className="px-4 py-2 font-medium">Target</th>
                <th className="px-4 py-2 font-medium">By</th>
              </tr>
            </thead>
            <tbody>
              {events.data.map((event) => (
                <tr key={event.id} className="border-b border-border last:border-0">
                  <td className="px-4 py-2 text-xs whitespace-nowrap text-muted-foreground">
                    {formatDateTime(event.created_at)}
                  </td>
                  <td className="px-4 py-2 font-mono text-xs">{event.action}</td>
                  <td className="px-4 py-2 text-xs break-all">
                    {event.target_type}
                    {event.target_id ? ` · ${event.target_id}` : ""}
                  </td>
                  <td className="px-4 py-2 text-xs">{event.actor_email ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ) : null}
    </section>
  );
}
