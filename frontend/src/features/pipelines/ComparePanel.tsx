import { Badge } from "@/components/ui/badge";
import { Spinner } from "@/components/ui/states";
import { contextOverlap } from "@/features/pipelines/compare";
import { AnswerText, RunBadges } from "@/features/pipelines/RunResults";
import type { RunState } from "@/features/pipelines/runState";
import type { ContextDocument } from "@/types/pipelines";

function Column({ title, run }: { title: string; run: RunState }) {
  return (
    <div className="flex min-w-0 flex-col gap-2 rounded-md border border-border p-3">
      <h4 className="text-sm font-semibold">{title}</h4>
      {run.phase === "running" ? <Spinner label="Running" /> : null}
      {run.phase === "failed" ? (
        <p role="alert" className="text-xs text-danger">
          {run.error}
        </p>
      ) : null}
      {run.phase === "cancelled" ? <p className="text-xs text-muted-foreground">Stopped.</p> : null}
      {run.result ? (
        <>
          <AnswerText answer={run.result.answer} />
          <RunBadges result={run.result} />
        </>
      ) : null}
    </div>
  );
}

function DocList({ label, docs }: { label: string; docs: ContextDocument[] }) {
  return (
    <div className="min-w-0">
      <h5 className="text-xs font-semibold text-muted-foreground">
        {label} ({docs.length})
      </h5>
      <ul className="mt-1 space-y-0.5 text-xs">
        {docs.map((d) => (
          <li key={d.chunk_id} className="truncate">
            {d.document_name} · chunk {d.chunk_index}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Current spec vs the naive-similarity baseline: answers, timings and context overlap. */
export function ComparePanel({ current, baseline }: { current: RunState; baseline: RunState }) {
  const overlap =
    current.result && baseline.result
      ? contextOverlap(current.result.documents, baseline.result.documents)
      : null;
  const speedup =
    current.result && baseline.result
      ? current.result.duration_ms - baseline.result.duration_ms
      : null;

  return (
    <section aria-label="Comparison" className="flex flex-col gap-3">
      <h3 className="text-sm font-semibold">Compare with naive similarity RAG</h3>
      <div className="grid gap-3 md:grid-cols-2">
        <Column title="Your pipeline" run={current} />
        <Column title="Naive similarity (baseline)" run={baseline} />
      </div>
      {overlap ? (
        <div className="flex flex-col gap-2 rounded-md border border-border p-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone={overlap.jaccard >= 0.8 ? "neutral" : "info"}>
              context overlap {Math.round(overlap.jaccard * 100)}%
            </Badge>
            {speedup !== null ? (
              <Badge>
                {speedup >= 0 ? "+" : ""}
                {Math.round(speedup)} ms vs baseline
              </Badge>
            ) : null}
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <DocList label="Only your pipeline found" docs={overlap.onlyA} />
            <DocList label="Both found" docs={overlap.shared} />
            <DocList label="Only the baseline found" docs={overlap.onlyB} />
          </div>
        </div>
      ) : null}
    </section>
  );
}
