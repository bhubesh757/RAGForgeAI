import { Link } from "react-router-dom";

import { StatusBadge } from "@/components/StatusBadge";
import { formatCount, formatDateTime, formatDuration } from "@/lib/format";
import type { RunSummary } from "@/types/api";

/** Tabular run history with links to run details. */
export function RunsTable({ projectId, runs }: { projectId: string; runs: RunSummary[] }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-border bg-surface">
      <table className="w-full text-sm">
        <thead className="border-b border-border text-left text-xs text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">
              Run
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Source
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Status
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Duration
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Tokens
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Created
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {runs.map((run) => (
            <tr key={run.id} className="hover:bg-muted/50">
              <td className="px-3 py-2">
                <Link
                  to={`/projects/${projectId}/runs/${run.id}`}
                  className="font-mono text-xs text-primary hover:underline"
                >
                  {run.id.slice(0, 8)}
                </Link>
              </td>
              <td className="px-3 py-2">
                {run.source}
                {run.flow_version ? ` · v${run.flow_version}` : ""}
              </td>
              <td className="px-3 py-2">
                <StatusBadge status={run.status} />
              </td>
              <td className="px-3 py-2 tabular-nums">{formatDuration(run.metrics.duration_ms)}</td>
              <td className="px-3 py-2 tabular-nums">{formatCount(run.metrics.total_tokens)}</td>
              <td className="px-3 py-2 text-muted-foreground">{formatDateTime(run.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
