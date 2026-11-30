import { ThumbsDown, ThumbsUp } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { Card } from "@/components/ui/card";
import {
  formatCostUsd,
  formatLatency,
  formatPercent,
  formatTokens,
  UNKNOWN,
} from "@/features/monitoring/format";
import { formatDateTime } from "@/lib/format";
import type {
  FeedbackSummary,
  MonitoringFailure,
  MonitoringTotals,
  TopError,
} from "@/types/monitoring";

function Tile({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "danger";
}) {
  return (
    <Card className="p-4">
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd
        className={`mt-1 text-2xl font-semibold tabular-nums ${tone === "danger" ? "text-danger" : ""}`}
      >
        {value}
      </dd>
      {hint ? <p className="mt-1 text-xs text-muted-foreground">{hint}</p> : null}
    </Card>
  );
}

/** Headline KPI tiles. Unknown cost renders as an em dash with a hint, never $0. */
export function KpiTiles({ totals }: { totals: MonitoringTotals }) {
  return (
    <section aria-label="Key metrics">
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Tile
          label="Runs"
          value={totals.runs.toLocaleString()}
          hint={`${totals.succeeded} succeeded · ${totals.running} running`}
        />
        <Tile
          label="Error rate"
          value={formatPercent(totals.error_rate)}
          hint={`${totals.failed} failed`}
          tone={totals.failed > 0 ? "danger" : undefined}
        />
        <Tile label="Latency p50" value={formatLatency(totals.p50_ms)} />
        <Tile label="Latency p95" value={formatLatency(totals.p95_ms)} />
        <Tile
          label="Total tokens"
          value={formatTokens(totals.total_tokens)}
          hint={`${formatTokens(totals.prompt_tokens)} in · ${formatTokens(totals.completion_tokens)} out`}
        />
        <Tile
          label="Cost"
          value={formatCostUsd(totals.cost_usd)}
          hint={totals.cost_usd === null ? "Not reported by providers" : undefined}
        />
      </dl>
    </section>
  );
}

export interface Column<T> {
  header: string;
  render: (row: T) => ReactNode;
  numeric?: boolean;
}

/** Small accessible breakdown table with a caption and an empty row. */
export function BreakdownTable<T>({
  title,
  rows,
  columns,
  rowKey,
  empty,
}: {
  title: string;
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  empty: string;
}) {
  return (
    <Card className="overflow-hidden">
      <h3 className="px-4 pt-3 text-sm font-semibold">{title}</h3>
      {rows.length === 0 ? (
        <p className="px-4 py-4 text-sm text-muted-foreground">{empty}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="mt-2 w-full text-sm">
            <caption className="sr-only">{title}</caption>
            <thead className="border-y border-border text-left text-xs text-muted-foreground">
              <tr>
                {columns.map((c) => (
                  <th
                    key={c.header}
                    scope="col"
                    className={`px-4 py-2 font-medium ${c.numeric ? "text-right" : ""}`}
                  >
                    {c.header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {rows.map((row) => (
                <tr key={rowKey(row)}>
                  {columns.map((c) => (
                    <td
                      key={c.header}
                      className={`px-4 py-2 ${c.numeric ? "text-right tabular-nums" : ""}`}
                    >
                      {c.render(row)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

/** Most frequent run errors, each linking a sample run. */
export function TopErrorsPanel({ projectId, errors }: { projectId: string; errors: TopError[] }) {
  return (
    <BreakdownTable
      title="Top errors"
      rows={errors}
      rowKey={(e) => `${e.code}:${e.message}`}
      empty="No errors in this window."
      columns={[
        {
          header: "Error",
          render: (e) => (
            <div className="min-w-0">
              <p className="font-mono text-xs text-danger">{e.code}</p>
              <p className="max-w-md truncate text-muted-foreground" title={e.message}>
                {e.message}
              </p>
            </div>
          ),
        },
        { header: "Count", numeric: true, render: (e) => e.count.toLocaleString() },
        { header: "Last seen", render: (e) => formatDateTime(e.last_seen) },
        {
          header: "Sample run",
          render: (e) =>
            e.sample_run_id ? (
              <Link
                to={`/projects/${projectId}/runs/${e.sample_run_id}`}
                className="font-mono text-xs text-primary hover:underline"
                aria-label={`Open sample run ${e.sample_run_id.slice(0, 8)} for ${e.code}`}
              >
                {e.sample_run_id.slice(0, 8)}
              </Link>
            ) : (
              UNKNOWN
            ),
        },
      ]}
    />
  );
}

/** Latest failed runs. */
export function RecentFailuresPanel({
  projectId,
  failures,
}: {
  projectId: string;
  failures: MonitoringFailure[];
}) {
  return (
    <BreakdownTable
      title="Recent failures"
      rows={failures}
      rowKey={(f) => f.run_id}
      empty="No failed runs in this window."
      columns={[
        {
          header: "Run",
          render: (f) => (
            <Link
              to={`/projects/${projectId}/runs/${f.run_id}`}
              className="font-mono text-xs text-primary hover:underline"
            >
              {f.run_id.slice(0, 8)}
            </Link>
          ),
        },
        { header: "Source", render: (f) => f.flow_name ?? f.source },
        {
          header: "Error",
          render: (f) => (
            <span className="block max-w-xs truncate" title={f.error?.message}>
              {f.error ? `${f.error.code}: ${f.error.message}` : f.status}
            </span>
          ),
        },
        { header: "Duration", numeric: true, render: (f) => formatLatency(f.duration_ms) },
        { header: "When", render: (f) => formatDateTime(f.created_at) },
      ]}
    />
  );
}

/** Playground 👍/👎 summary. */
export function FeedbackPanel({ feedback }: { feedback: FeedbackSummary }) {
  const coverage = feedback.total_answers > 0 ? feedback.rated / feedback.total_answers : null;
  const positive = feedback.rated > 0 ? feedback.up / feedback.rated : null;
  return (
    <Card className="p-4">
      <h3 className="text-sm font-semibold">Answer feedback</h3>
      {feedback.rated === 0 ? (
        <p className="mt-2 text-sm text-muted-foreground">
          No ratings yet. Thumbs up or down on a playground answer to see them here.
        </p>
      ) : (
        <dl className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
          <div className="flex items-center gap-2">
            <ThumbsUp className="size-4 text-success" aria-hidden />
            <dt className="sr-only">Thumbs up</dt>
            <dd className="text-lg font-semibold tabular-nums">{feedback.up}</dd>
          </div>
          <div className="flex items-center gap-2">
            <ThumbsDown className="size-4 text-danger" aria-hidden />
            <dt className="sr-only">Thumbs down</dt>
            <dd className="text-lg font-semibold tabular-nums">{feedback.down}</dd>
          </div>
          <div className="text-muted-foreground">
            <dt className="inline">Positive: </dt>
            <dd className="inline font-medium text-foreground">{formatPercent(positive)}</dd>
          </div>
          <div className="text-muted-foreground">
            <dt className="inline">Rated: </dt>
            <dd className="inline font-medium text-foreground">
              {feedback.rated} of {feedback.total_answers} answers ({formatPercent(coverage)})
            </dd>
          </div>
        </dl>
      )}
    </Card>
  );
}
