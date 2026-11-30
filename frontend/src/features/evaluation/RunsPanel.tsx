import { useState } from "react";

import { StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import {
  compareRuns,
  deltaTone,
  formatDelta,
  formatScoreValue,
  metricLabel,
} from "@/features/evaluation/metrics";
import { ProgressBar } from "@/features/evaluation/ProgressBar";
import { useEvalRuns, type PollOptions } from "@/hooks/useEvaluations";
import { formatDateTime, formatDuration } from "@/lib/format";
import { cn } from "@/lib/cn";
import type { EvalRun } from "@/types/evaluation";

/** Runs of one dataset: status, progress, select one to see its report. */
export function RunsList({
  projectId,
  datasetId,
  selectedRunId,
  onSelect,
  onRunEvaluation,
  pollOptions,
}: {
  projectId: string;
  datasetId: string;
  selectedRunId: string | null;
  onSelect: (runId: string) => void;
  onRunEvaluation: () => void;
  pollOptions?: PollOptions;
}) {
  const runs = useEvalRuns(projectId, datasetId, pollOptions);
  if (runs.isLoading) return <LoadingState label="Loading runs" />;
  if (runs.error) return <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />;
  const items = runs.data ?? [];
  if (items.length === 0) {
    return (
      <EmptyState
        title="No evaluation runs yet"
        description="Run the dataset against a flow or a code pipeline to get scores."
        action={
          <Button size="sm" onClick={onRunEvaluation}>
            Run evaluation
          </Button>
        }
      />
    );
  }
  return (
    <div className="overflow-x-auto rounded-lg border border-border bg-surface">
      <table className="w-full text-sm" aria-label="Evaluation runs">
        <thead className="border-b border-border text-left text-xs text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">
              Target
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Status
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Progress
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Errored
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Created
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {items.map((run) => {
            const selected = run.id === selectedRunId;
            return (
              <tr key={run.id} className={cn("hover:bg-muted/50", selected && "bg-accent/40")}>
                <td className="px-3 py-2">
                  <span className="font-medium">{run.target_label}</span>
                  {run.rerun_of ? (
                    <span className="ml-1 text-xs text-muted-foreground">(re-run)</span>
                  ) : null}
                </td>
                <td className="px-3 py-2">
                  <StatusBadge status={run.status} />
                </td>
                <td className="px-3 py-2">
                  <ProgressBar run={run} label={`Progress of ${run.target_label}`} />
                </td>
                <td className="px-3 py-2 tabular-nums">{run.failed}</td>
                <td className="px-3 py-2 whitespace-nowrap text-muted-foreground">
                  {formatDateTime(run.created_at)}
                </td>
                <td className="px-3 py-2 text-right">
                  <Button
                    variant={selected ? "primary" : "secondary"}
                    size="sm"
                    aria-pressed={selected}
                    onClick={() => onSelect(run.id)}
                  >
                    {selected ? "Viewing" : "View report"}
                  </Button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function runOptionLabel(run: EvalRun): string {
  return `${run.target_label} — ${formatDateTime(run.created_at)}`;
}

const TONE_CLASS = {
  better: "text-success",
  worse: "text-danger",
  same: "text-muted-foreground",
  unknown: "text-muted-foreground",
} as const;

/** Compare two finished runs: per-metric mean deltas plus latency. */
export function CompareRuns({ runs }: { runs: EvalRun[] }) {
  const finished = runs.filter((run) => run.summary !== null);
  const [baselineId, setBaselineId] = useState("");
  const [candidateId, setCandidateId] = useState("");

  if (finished.length < 2) {
    return (
      <p className="text-sm text-muted-foreground">
        Finish at least two runs on this dataset to compare them.
      </p>
    );
  }
  // Default: newest run as candidate, the one before it as baseline.
  const candidate = finished.find((r) => r.id === candidateId) ?? finished[0];
  const baseline =
    finished.find((r) => r.id === baselineId) ?? finished.find((r) => r.id !== candidate.id)!;
  const deltas = compareRuns(baseline, candidate);
  const latency = [
    {
      label: "Latency p50",
      a: baseline.summary?.latency_p50_ms ?? null,
      b: candidate.summary?.latency_p50_ms ?? null,
    },
    {
      label: "Latency p95",
      a: baseline.summary?.latency_p95_ms ?? null,
      b: candidate.summary?.latency_p95_ms ?? null,
    },
  ];

  return (
    <Card className="flex flex-col gap-3 p-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="eval-compare-baseline" label="Baseline run">
          <Select
            id="eval-compare-baseline"
            value={baseline.id}
            onChange={(e) => setBaselineId(e.target.value)}
          >
            {finished.map((run) => (
              <option key={run.id} value={run.id}>
                {runOptionLabel(run)}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="eval-compare-candidate" label="Compared run">
          <Select
            id="eval-compare-candidate"
            value={candidate.id}
            onChange={(e) => setCandidateId(e.target.value)}
          >
            {finished.map((run) => (
              <option key={run.id} value={run.id}>
                {runOptionLabel(run)}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <p className="text-xs text-muted-foreground">
        Δ = compared − baseline. Green is an improvement (higher score, or lower latency).
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label="Run comparison">
          <thead className="border-b border-border text-left text-xs text-muted-foreground">
            <tr>
              <th scope="col" className="px-3 py-2 font-medium">
                Metric
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Baseline
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Compared
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Δ
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {deltas.map((row) => (
              <tr key={row.name}>
                <th scope="row" className="px-3 py-2 text-left font-normal">
                  {metricLabel(row.name)}
                </th>
                <td className="px-3 py-2 text-right tabular-nums">
                  {formatScoreValue(row.baseline)}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {formatScoreValue(row.candidate)}
                </td>
                <td
                  className={cn(
                    "px-3 py-2 text-right font-medium tabular-nums",
                    TONE_CLASS[deltaTone(row.delta)],
                  )}
                >
                  {formatDelta(row.delta)}
                </td>
              </tr>
            ))}
            {latency.map((row) => {
              const delta = row.a === null || row.b === null ? null : row.b - row.a;
              return (
                <tr key={row.label}>
                  <th scope="row" className="px-3 py-2 text-left font-normal">
                    {row.label}
                  </th>
                  <td className="px-3 py-2 text-right tabular-nums">{formatDuration(row.a)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatDuration(row.b)}</td>
                  <td
                    className={cn(
                      "px-3 py-2 text-right font-medium tabular-nums",
                      TONE_CLASS[deltaTone(delta, false)],
                    )}
                  >
                    {delta === null
                      ? "—"
                      : `${delta > 0 ? "+" : delta < 0 ? "−" : ""}${formatDuration(Math.abs(delta))}`}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
