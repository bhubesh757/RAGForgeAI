import { ChevronDown, ChevronRight, ExternalLink, RotateCcw, Square } from "lucide-react";
import { Fragment, useState } from "react";
import { Link } from "react-router-dom";

import { StatusBadge } from "@/components/StatusBadge";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/ui/states";
import {
  caseVerdict,
  describeMetric,
  describeSummaryMetric,
  expectedSourceHits,
  metricHelp,
  metricLabel,
  sortMetricNames,
  sourceMatches,
  PASS_THRESHOLD,
  type CaseVerdict,
  type MetricDisplay,
} from "@/features/evaluation/metrics";
import { ProgressBar } from "@/features/evaluation/ProgressBar";
import {
  isActiveEvalRun,
  useCancelEvalRun,
  useEvalResults,
  useEvalRun,
  useRerunFailedEvalRun,
  type PollOptions,
} from "@/hooks/useEvaluations";
import { formatDateTime, formatDuration, formatScore } from "@/lib/format";
import { cn } from "@/lib/cn";
import { errorMessage } from "@/services/http";
import type { EvalResult, EvalRun } from "@/types/evaluation";

const VERDICT_TONE: Record<CaseVerdict, BadgeTone> = {
  pass: "success",
  fail: "danger",
  error: "warning",
};

/** Renders one metric value: a number, an error badge (with message), or "—". */
export function MetricText({ display }: { display: MetricDisplay }) {
  if (display.kind === "error") {
    return (
      <Badge tone="danger" title={display.message}>
        error
      </Badge>
    );
  }
  if (display.kind === "missing") {
    return (
      <span className="text-muted-foreground" title="Not measured">
        —
      </span>
    );
  }
  return <span className="tabular-nums">{display.text}</span>;
}

/** Full report for one evaluation run; polls while it is queued/running. */
export function RunReport({
  projectId,
  runId,
  onRunCreated,
  pollOptions,
}: {
  projectId: string;
  runId: string;
  onRunCreated: (run: EvalRun) => void;
  pollOptions?: PollOptions;
}) {
  const runQuery = useEvalRun(projectId, runId, pollOptions);
  const run = runQuery.data;
  const results = useEvalResults(projectId, run);
  const cancel = useCancelEvalRun(projectId);
  const rerun = useRerunFailedEvalRun(projectId);

  if (runQuery.isLoading) return <LoadingState label="Loading run" />;
  if (runQuery.error || !run) {
    return <ErrorState error={runQuery.error} onRetry={() => void runQuery.refetch()} />;
  }

  const active = isActiveEvalRun(run.status);
  const resultItems = results.data ?? [];
  // The backend re-runs cases whose execution failed (low scores are not failures).
  const hasFailures = run.failed > 0;
  const actionError = cancel.error ?? rerun.error;

  return (
    <section aria-label="Run report" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold break-words">{run.target_label}</h2>
          <p className="text-sm text-muted-foreground">
            {run.dataset_name} · top k {run.config.top_k}
            {run.config.judge ? " · LLM judge" : ""} · evaluator {run.evaluator_version} ·{" "}
            {formatDateTime(run.created_at)}
            {run.rerun_of ? " · re-run of failed cases" : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={run.status} />
          {active ? (
            <Button
              variant="secondary"
              size="sm"
              disabled={cancel.isPending}
              onClick={() => cancel.mutate(run.id)}
            >
              <Square aria-hidden /> Cancel
            </Button>
          ) : (
            <Button
              variant="secondary"
              size="sm"
              disabled={!hasFailures || rerun.isPending}
              title={
                hasFailures ? undefined : "No errored cases to re-run (low scores are not re-run)"
              }
              onClick={() => rerun.mutate(run.id, { onSuccess: onRunCreated })}
            >
              <RotateCcw aria-hidden /> Re-run failed
            </Button>
          )}
        </div>
      </div>

      <ProgressBar run={run} label="Evaluation progress" />

      {actionError ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(actionError)}
        </p>
      ) : null}
      {run.error ? (
        <div role="alert" className="rounded-md border border-danger/40 bg-danger/5 p-3 text-sm">
          <span className="font-medium text-danger">{run.error.code}</span>: {run.error.message}
        </div>
      ) : null}

      <SummaryCards run={run} />

      <CaseResults
        projectId={projectId}
        results={resultItems}
        loading={results.isLoading}
        error={results.error}
      />
    </section>
  );
}

function SummaryCards({ run }: { run: EvalRun }) {
  const summary = run.summary;
  if (!summary) {
    return (
      <p className="text-sm text-muted-foreground">
        {isActiveEvalRun(run.status)
          ? "Scores appear when the run finishes."
          : "No summary was recorded for this run."}
      </p>
    );
  }
  const names = sortMetricNames(Object.keys(summary.metrics));
  return (
    <div className="flex flex-col gap-3">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4" aria-label="Run totals">
        <Stat label="Cases succeeded" value={String(summary.cases_succeeded)} />
        <Stat label="Cases errored" value={String(summary.cases_failed)} />
        <Stat label="Latency p50" value={formatDuration(summary.latency_p50_ms)} />
        <Stat label="Latency p95" value={formatDuration(summary.latency_p95_ms)} />
      </dl>
      {names.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No metrics could be computed — add expected answers or expected sources to the cases.
        </p>
      ) : (
        <ul aria-label="Metrics" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {names.map((name) => {
            const metric = summary.metrics[name];
            const display = describeSummaryMetric(metric);
            const help = metricHelp(name);
            return (
              <li key={name}>
                <Card className="flex h-full flex-col gap-1 p-3">
                  <div className="flex items-baseline justify-between gap-2">
                    <h3 className="text-sm font-medium">{metricLabel(name)}</h3>
                    <span className="text-xl font-semibold">
                      <MetricText display={display} />
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    mean over {metric.count} case{metric.count === 1 ? "" : "s"}
                    {metric.errors > 0 ? (
                      <span className="text-danger">
                        {" "}
                        · {metric.errors} error{metric.errors === 1 ? "" : "s"}
                      </span>
                    ) : null}
                  </p>
                  {display.kind === "error" ? (
                    <p className="text-xs text-danger">{display.message}</p>
                  ) : null}
                  {help ? <p className="mt-1 text-xs text-muted-foreground">{help}</p> : null}
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <Card className="p-3">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
    </Card>
  );
}

function CaseResults({
  projectId,
  results,
  loading,
  error,
}: {
  projectId: string;
  results: EvalResult[];
  loading: boolean;
  error: unknown;
}) {
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(new Set());
  const [onlyFailing, setOnlyFailing] = useState(false);

  if (loading) return <LoadingState label="Loading case results" />;
  if (error) return <ErrorState error={error} />;
  if (results.length === 0) {
    return <p className="text-sm text-muted-foreground">No case results yet.</p>;
  }

  const numbers = new Map(results.map((r, index) => [r.id, index + 1]));
  const shown = onlyFailing ? results.filter((r) => caseVerdict(r) !== "pass") : results;
  const toggle = (id: string) =>
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Cases</h3>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={onlyFailing}
            onChange={(e) => setOnlyFailing(e.target.checked)}
          />
          Only failing cases
        </label>
      </div>
      <p className="text-xs text-muted-foreground">
        A case passes when it ran without errors and every score is at least{" "}
        {PASS_THRESHOLD.toFixed(1)}. All scores range from 0 to 1 — higher is better. “—” means not
        measured (the case has no expected answer or sources for that metric).
      </p>
      <div className="overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="w-full text-sm" aria-label="Case results">
          <thead className="border-b border-border text-left text-xs text-muted-foreground">
            <tr>
              <th scope="col" className="w-10 px-3 py-2 font-medium">
                <span className="sr-only">Details</span>
              </th>
              <th scope="col" className="w-10 px-3 py-2 font-medium">
                #
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Question
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Result
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Duration
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {shown.map((result) => {
              const verdict = caseVerdict(result);
              const open = expanded.has(result.id);
              const detailId = `eval-case-detail-${result.id}`;
              const number = numbers.get(result.id) ?? result.position;
              return (
                <Fragment key={result.id}>
                  <tr className="align-top hover:bg-muted/50">
                    <td className="px-3 py-2">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-expanded={open}
                        aria-controls={open ? detailId : undefined}
                        aria-label={`${open ? "Hide" : "Show"} details for case ${number}`}
                        onClick={() => toggle(result.id)}
                      >
                        {open ? <ChevronDown aria-hidden /> : <ChevronRight aria-hidden />}
                      </Button>
                    </td>
                    <td className="px-3 py-2 text-muted-foreground tabular-nums">{number}</td>
                    <td className="min-w-48 px-3 py-2">{result.question}</td>
                    <td className="px-3 py-2">
                      <Badge tone={VERDICT_TONE[verdict]}>{verdict}</Badge>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap tabular-nums">
                      {formatDuration(result.duration_ms)}
                    </td>
                  </tr>
                  {open ? (
                    <tr id={detailId} className="bg-muted/30">
                      <td colSpan={5} className="px-3 py-3">
                        <CaseDetail projectId={projectId} result={result} number={number} />
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function TextBlock({ label, text }: { label: string; text: string | null }) {
  return (
    <div className="flex flex-col gap-1">
      <h4 className="text-xs font-semibold text-muted-foreground uppercase">{label}</h4>
      {text ? (
        <p className="text-sm break-words whitespace-pre-wrap">{text}</p>
      ) : (
        <p className="text-sm text-muted-foreground">—</p>
      )}
    </div>
  );
}

function CaseDetail({
  projectId,
  result,
  number,
}: {
  projectId: string;
  result: EvalResult;
  number: number;
}) {
  const metricNames = sortMetricNames(Object.keys(result.metrics));
  const expectedHits = expectedSourceHits(result);
  return (
    <div role="region" aria-label={`Case ${number} details`} className="flex flex-col gap-4">
      <TextBlock label="Question" text={result.question} />
      <div className="grid gap-4 md:grid-cols-2">
        <TextBlock label="Answer" text={result.answer} />
        <TextBlock label="Expected answer" text={result.expected_answer} />
      </div>
      {result.error ? (
        <p role="alert" className="text-sm text-danger">
          <span className="font-medium">{result.error.code}</span>: {result.error.message}
        </p>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-1">
          <h4 className="text-xs font-semibold text-muted-foreground uppercase">
            Retrieved sources
          </h4>
          {result.retrieved.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nothing retrieved.</p>
          ) : (
            <ol aria-label="Retrieved sources" className="flex flex-col gap-1 text-sm">
              {result.retrieved.map((chunk, index) => {
                const match = sourceMatches(chunk.filename, result.expected_sources);
                return (
                  <li
                    key={`${chunk.filename}-${chunk.chunk_index}-${index}`}
                    className={cn(
                      "flex flex-wrap items-center gap-2 rounded px-2 py-1",
                      match ? "bg-success/10" : "",
                    )}
                  >
                    <span className="text-xs text-muted-foreground tabular-nums">{index + 1}.</span>
                    <span className="font-mono text-xs break-all">{chunk.filename}</span>
                    <span className="text-xs text-muted-foreground">
                      chunk {chunk.chunk_index} · score {formatScore(chunk.score)}
                    </span>
                    {match ? <Badge tone="success">expected</Badge> : null}
                  </li>
                );
              })}
            </ol>
          )}
        </div>
        <div className="flex flex-col gap-1">
          <h4 className="text-xs font-semibold text-muted-foreground uppercase">
            Expected sources
          </h4>
          {expectedHits.length === 0 ? (
            <p className="text-sm text-muted-foreground">None set.</p>
          ) : (
            <ul aria-label="Expected sources" className="flex flex-col gap-1 text-sm">
              {expectedHits.map((hit) => (
                <li key={hit.filename} className="flex flex-wrap items-center gap-2 px-2 py-1">
                  <span className="font-mono text-xs break-all">{hit.filename}</span>
                  <Badge tone={hit.found ? "success" : "danger"}>
                    {hit.found ? "found" : "missed"}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="flex flex-col gap-1">
        <h4 className="text-xs font-semibold text-muted-foreground uppercase">Metrics</h4>
        {metricNames.length === 0 ? (
          <p className="text-sm text-muted-foreground">No metrics for this case.</p>
        ) : (
          <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
            {metricNames.map((name) => {
              const display = describeMetric(result.metrics[name]);
              return (
                <div key={name} className="flex items-baseline justify-between gap-2">
                  <dt title={metricHelp(name) ?? undefined}>{metricLabel(name)}</dt>
                  <dd className="flex flex-col items-end text-right">
                    <MetricText display={display} />
                    {display.kind === "error" ? (
                      <span className="text-xs text-danger">{display.message}</span>
                    ) : null}
                  </dd>
                </div>
              );
            })}
          </dl>
        )}
      </div>

      {result.run_id ? (
        <Link
          to={`/projects/${projectId}/runs/${result.run_id}`}
          className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
        >
          Open run trace <ExternalLink className="size-3.5" aria-hidden />
        </Link>
      ) : null}
    </div>
  );
}
