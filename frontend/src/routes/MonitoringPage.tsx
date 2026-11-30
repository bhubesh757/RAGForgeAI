import { Activity, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { formatLatency, formatTokens } from "@/features/monitoring/format";
import { LatencyChart, RunsOverTimeChart } from "@/features/monitoring/MonitoringCharts";
import {
  BreakdownTable,
  FeedbackPanel,
  KpiTiles,
  RecentFailuresPanel,
  TopErrorsPanel,
} from "@/features/monitoring/MonitoringPanels";
import { formatDateTime } from "@/lib/format";
import { useMonitoringFailures, useMonitoringSummary } from "@/hooks/useMonitoring";
import type { MonitoringSource, MonitoringWindow } from "@/types/monitoring";

const WINDOWS: { value: MonitoringWindow; label: string }[] = [
  { value: "24h", label: "Last 24 hours" },
  { value: "7d", label: "Last 7 days" },
  { value: "30d", label: "Last 30 days" },
];

/** Project monitoring dashboard: KPIs, charts, breakdowns, errors and feedback (30s refresh). */
export function MonitoringPage() {
  const { projectId = "" } = useParams();
  const [window, setWindow] = useState<MonitoringWindow>("24h");
  const [source, setSource] = useState<MonitoringSource | "">("");
  const summary = useMonitoringSummary(projectId, { window, source: source || undefined });
  const failuresQuery = useMonitoringFailures(projectId, window);
  const failures = (failuresQuery.data ?? []).filter((f) => !source || f.source === source);
  const data = summary.data;

  const updated = summary.dataUpdatedAt
    ? new Date(summary.dataUpdatedAt).toLocaleTimeString()
    : null;

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-6">
      <PageHeader
        title="Monitoring"
        description="Runs, latency, failures, tokens, cost and feedback."
        actions={
          <>
            <Select
              aria-label="Time window"
              value={window}
              onChange={(e) => setWindow(e.target.value as MonitoringWindow)}
              className="w-40"
            >
              {WINDOWS.map((w) => (
                <option key={w.value} value={w.value}>
                  {w.label}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Filter by source"
              value={source}
              onChange={(e) => setSource(e.target.value as MonitoringSource | "")}
              className="w-40"
            >
              <option value="">All sources</option>
              <option value="flow">Flow</option>
              <option value="playground">Playground</option>
              <option value="deployment">Deployment</option>
              <option value="evaluation">Evaluation</option>
            </Select>
            <Button
              variant="secondary"
              onClick={() => {
                void summary.refetch();
                void failuresQuery.refetch();
              }}
              aria-label="Refresh now"
            >
              <RefreshCw className={summary.isFetching ? "animate-spin" : ""} aria-hidden />
              Refresh
            </Button>
          </>
        }
      />
      <p role="status" className="-mt-4 mb-4 text-xs text-muted-foreground">
        {updated ? `Last updated ${updated} · refreshes every 30 s` : "Waiting for data"}
      </p>

      {summary.isLoading ? <LoadingState label="Loading monitoring data" /> : null}
      {summary.error ? (
        <ErrorState error={summary.error} onRetry={() => void summary.refetch()} />
      ) : null}

      {data && data.totals.runs === 0 ? (
        <EmptyState
          icon={<Activity />}
          title="No runs in this window"
          description={
            source
              ? "No runs match this source in the selected window. Try another source or a longer window."
              : "Run a flow, ask a question in the playground or invoke a deployment and metrics will appear here."
          }
          action={
            <Button asChild variant="secondary">
              <Link to={`/projects/${projectId}/flows`}>Go to flows</Link>
            </Button>
          }
        />
      ) : null}

      {data && data.totals.runs > 0 ? (
        <div className="space-y-6">
          <KpiTiles totals={data.totals} />
          <div className="grid gap-4 lg:grid-cols-2">
            <RunsOverTimeChart points={data.timeseries} bucket={data.bucket} />
            <LatencyChart points={data.timeseries} bucket={data.bucket} />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <BreakdownTable
              title="By source"
              rows={data.by_source}
              rowKey={(r) => r.source}
              empty="No runs."
              columns={[
                { header: "Source", render: (r) => r.source },
                { header: "Runs", numeric: true, render: (r) => r.runs.toLocaleString() },
                { header: "Failed", numeric: true, render: (r) => r.failed.toLocaleString() },
                { header: "p95", numeric: true, render: (r) => formatLatency(r.p95_ms) },
              ]}
            />
            <BreakdownTable
              title="By flow"
              rows={data.by_flow}
              rowKey={(r) => r.flow_id}
              empty="No flow runs."
              columns={[
                {
                  header: "Flow",
                  render: (r) => (
                    <Link
                      to={`/projects/${projectId}/flows/${r.flow_id}`}
                      className="text-primary hover:underline"
                    >
                      {r.flow_name}
                    </Link>
                  ),
                },
                { header: "Runs", numeric: true, render: (r) => r.runs.toLocaleString() },
                { header: "Failed", numeric: true, render: (r) => r.failed.toLocaleString() },
                { header: "p95", numeric: true, render: (r) => formatLatency(r.p95_ms) },
                { header: "Tokens", numeric: true, render: (r) => formatTokens(r.total_tokens) },
              ]}
            />
            <BreakdownTable
              title="By deployment"
              rows={data.by_deployment}
              rowKey={(r) => r.deployment_id}
              empty="No deployment invocations."
              columns={[
                {
                  header: "Deployment",
                  render: (r) => (
                    <span>
                      {r.name}{" "}
                      <span className="font-mono text-xs text-muted-foreground">{r.slug}</span>
                    </span>
                  ),
                },
                {
                  header: "Invocations",
                  numeric: true,
                  render: (r) => r.invocations.toLocaleString(),
                },
                { header: "Failed", numeric: true, render: (r) => r.failed.toLocaleString() },
                { header: "p95", numeric: true, render: (r) => formatLatency(r.p95_ms) },
                { header: "Last invoked", render: (r) => formatDateTime(r.last_invoked_at) },
              ]}
            />
            <BreakdownTable
              title="By node type"
              rows={data.node_types}
              rowKey={(r) => r.node_type}
              empty="No node executions."
              columns={[
                {
                  header: "Node type",
                  render: (r) => <span className="font-mono text-xs">{r.node_type}</span>,
                },
                {
                  header: "Executions",
                  numeric: true,
                  render: (r) => r.executions.toLocaleString(),
                },
                { header: "Failed", numeric: true, render: (r) => r.failed.toLocaleString() },
                { header: "p95", numeric: true, render: (r) => formatLatency(r.p95_ms) },
              ]}
            />
          </div>
          <TopErrorsPanel projectId={projectId} errors={data.top_errors} />
          <RecentFailuresPanel projectId={projectId} failures={failures} />
          <FeedbackPanel feedback={data.feedback} />
        </div>
      ) : null}
    </div>
  );
}
