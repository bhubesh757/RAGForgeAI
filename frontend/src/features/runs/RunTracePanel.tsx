import { ChevronRight, Wifi, WifiOff } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { agentStepsFromOutputs } from "@/features/runs/agentSteps";
import { AgentStepsTimeline } from "@/features/runs/AgentStepsTimeline";
import { JsonView } from "@/features/runs/JsonView";
import type { LiveRunTrace } from "@/hooks/useRuns";
import { formatCost, formatCount, formatDateTime, formatDuration } from "@/lib/format";
import type { NodeRun } from "@/types/api";

interface RunTracePanelProps {
  trace: LiveRunTrace;
  /** Node IDs in display order (e.g. graph order); nodes seen only in events are appended. */
  nodeOrder?: string[];
  /** Optional display name per node ID. */
  nodeLabels?: Record<string, string>;
}

const CONNECTION_TEXT = {
  connecting: "Connecting to live events…",
  open: "Live",
  reconnecting: "Connection lost, reconnecting…",
  closed: "Run finished",
  interrupted: "Live updates interrupted",
} as const;

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm font-medium tabular-nums">{value}</dd>
    </div>
  );
}

/** Run status, metrics, outputs, and an expandable per-node trace (inputs, outputs, logs, errors). */
export function RunTracePanel({ trace, nodeOrder = [], nodeLabels = {} }: RunTracePanelProps) {
  if (trace.isLoading) return <LoadingState label="Loading run" />;
  if (trace.error) return <ErrorState error={trace.error} onRetry={trace.refetch} />;
  const { detail, state } = trace;
  if (!detail || !state) return null;

  const persisted = new Map<string, NodeRun>(detail.node_runs.map((n) => [n.node_id, n]));
  const ids = [...nodeOrder];
  for (const id of [...Object.keys(state.nodes), ...persisted.keys()])
    if (!ids.includes(id)) ids.push(id);
  const metrics = state.metrics ?? detail.metrics;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <StatusBadge status={state.status} />
        <span className="font-mono text-xs text-muted-foreground">run {detail.id}</span>
        {trace.connection ? (
          <span
            className="inline-flex items-center gap-1 text-xs text-muted-foreground"
            role={trace.connection === "interrupted" ? "alert" : "status"}
          >
            {trace.connection === "interrupted" || trace.connection === "reconnecting" ? (
              <WifiOff className="size-3.5" aria-hidden />
            ) : (
              <Wifi className="size-3.5" aria-hidden />
            )}
            {trace.connectionDetail ?? CONNECTION_TEXT[trace.connection]}
          </span>
        ) : null}
      </div>

      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        <Metric label="Duration" value={formatDuration(metrics.duration_ms)} />
        <Metric label="Prompt tokens" value={formatCount(metrics.prompt_tokens)} />
        <Metric label="Completion tokens" value={formatCount(metrics.completion_tokens)} />
        <Metric label="Total tokens" value={formatCount(metrics.total_tokens)} />
        <Metric label="Cost" value={formatCost(metrics.cost_usd)} />
      </dl>
      <p className="text-xs text-muted-foreground">
        Started {formatDateTime(detail.started_at)} · Finished {formatDateTime(detail.finished_at)}.
        Unknown metrics show “—”.
      </p>

      {state.error ? (
        <div role="alert" className="rounded-md border border-danger/40 bg-danger/5 p-3 text-sm">
          <span className="font-mono text-xs text-danger">{state.error.code}</span>
          <p>{state.error.message}</p>
        </div>
      ) : null}

      {detail.outputs && Object.keys(detail.outputs).length > 0 ? (
        <section>
          <h3 className="mb-1 text-sm font-semibold">Outputs</h3>
          <JsonView label="Run outputs" value={detail.outputs} />
        </section>
      ) : null}

      <section>
        <h3 className="mb-2 text-sm font-semibold">Nodes</h3>
        {ids.length === 0 ? (
          <p className="text-sm text-muted-foreground">No node activity yet.</p>
        ) : null}
        <ul aria-label="Node trace" className="space-y-2">
          {ids.map((id) => {
            const live = state.nodes[id];
            const record = persisted.get(id);
            const status = live?.status ?? record?.status ?? "pending";
            const logs = live?.logs ?? record?.logs ?? [];
            const error = live?.error ?? record?.error ?? null;
            const steps = record ? agentStepsFromOutputs(record.outputs) : null;
            return (
              <li key={id} className="rounded-md border border-border">
                <details>
                  <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm [&::-webkit-details-marker]:hidden">
                    <ChevronRight
                      className="size-4 shrink-0 transition-transform [details[open]_&]:rotate-90"
                      aria-hidden
                    />
                    <span className="font-medium">{nodeLabels[id] ?? id}</span>
                    {record ? (
                      <span className="font-mono text-xs text-muted-foreground">
                        {record.node_type}
                      </span>
                    ) : null}
                    <span className="ml-auto flex items-center gap-2">
                      {steps ? <Badge tone="info">{steps.length} steps</Badge> : null}
                      {logs.length > 0 ? <Badge>{logs.length} logs</Badge> : null}
                      <span className="text-xs text-muted-foreground tabular-nums">
                        {formatDuration(live?.durationMs ?? record?.duration_ms)}
                      </span>
                      <StatusBadge status={status} />
                    </span>
                  </summary>
                  <div className="space-y-3 border-t border-border p-3">
                    {error ? (
                      <div role="alert" className="text-sm text-danger">
                        <span className="font-mono text-xs">{error.code}</span>: {error.message}
                      </div>
                    ) : null}
                    {record ? (
                      <>
                        <p className="text-xs text-muted-foreground">
                          Attempts {record.attempts}
                          {record.metrics.provider ? ` · ${record.metrics.provider}` : ""}
                          {record.metrics.model ? ` / ${record.metrics.model}` : ""}
                          {record.metrics.total_tokens !== undefined &&
                          record.metrics.total_tokens !== null
                            ? ` · ${formatCount(record.metrics.total_tokens)} tokens`
                            : ""}
                        </p>
                        {steps ? (
                          <div>
                            <h4 className="mb-2 text-xs font-semibold">Agent steps</h4>
                            <AgentStepsTimeline steps={steps} label={`${id} agent steps`} />
                          </div>
                        ) : null}
                        <div className="grid gap-3 lg:grid-cols-2">
                          <div>
                            <h4 className="mb-1 text-xs font-semibold">Inputs</h4>
                            <JsonView label={`${id} inputs`} value={record.inputs} />
                          </div>
                          <div>
                            <h4 className="mb-1 text-xs font-semibold">Outputs</h4>
                            <JsonView label={`${id} outputs`} value={record.outputs} />
                          </div>
                        </div>
                      </>
                    ) : (
                      <p className="text-xs text-muted-foreground">
                        Inputs and outputs appear when the node finishes.
                      </p>
                    )}
                    {logs.length > 0 ? (
                      <div>
                        <h4 className="mb-1 text-xs font-semibold">Logs</h4>
                        <ol className="max-h-48 overflow-auto rounded-md bg-muted p-2 font-mono text-xs">
                          {logs.map((log, i) => (
                            <li key={`${log.ts}-${i}`}>
                              <span className="text-muted-foreground">
                                {new Date(log.ts).toLocaleTimeString()}
                              </span>{" "}
                              <span
                                className={
                                  log.level === "error"
                                    ? "text-danger"
                                    : log.level === "warning"
                                      ? "text-warning"
                                      : ""
                                }
                              >
                                [{log.level}]
                              </span>{" "}
                              {log.message}
                            </li>
                          ))}
                        </ol>
                      </div>
                    ) : null}
                  </div>
                </details>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
