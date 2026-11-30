import { X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { groundednessTone } from "@/features/pipelines/compare";
import type { NodeRunState } from "@/features/pipelines/runState";
import { formatDuration, formatScore } from "@/lib/format";
import type { CandidatePreview, StageSummary, TopologyNode } from "@/types/pipelines";

export function FoundByBadges({ foundBy }: { foundBy: string[] }) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      {foundBy.map((source) => (
        <Badge key={source} tone="info">
          {source}
        </Badge>
      ))}
    </span>
  );
}

function CandidatesTable({ rows, caption }: { rows: CandidatePreview[]; caption: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs">
        <caption className="mb-1 text-left text-xs font-semibold text-muted-foreground">
          {caption}
        </caption>
        <thead className="text-muted-foreground">
          <tr className="border-b border-border">
            <th scope="col" className="py-1 pr-2 font-medium">
              Document
            </th>
            <th scope="col" className="py-1 pr-2 font-medium">
              Chunk
            </th>
            <th scope="col" className="py-1 pr-2 font-medium">
              Score
            </th>
            <th scope="col" className="py-1 pr-2 font-medium">
              Found by
            </th>
            <th scope="col" className="py-1 font-medium">
              Excerpt
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.chunk_id} className="border-b border-border/60 align-top">
              <td className="py-1 pr-2 font-medium">{row.document_name}</td>
              <td className="py-1 pr-2">{row.chunk_index}</td>
              <td className="py-1 pr-2 font-mono">{formatScore(row.score)}</td>
              <td className="py-1 pr-2">
                <FoundByBadges foundBy={row.found_by} />
              </td>
              <td className="py-1 text-muted-foreground">
                <span className="line-clamp-2">{row.excerpt}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function hits(label: string, counts: number[] | undefined) {
  if (!counts) return null;
  return (
    <li>
      {label}: {counts.join(" + ")} ({counts.reduce((a, b) => a + b, 0)} total)
    </li>
  );
}

function SummaryView({ summary }: { summary: StageSummary & { note?: string } }) {
  return (
    <div className="flex flex-col gap-3 text-sm">
      {summary.queries && summary.queries.length > 0 ? (
        <div>
          <h4 className="text-xs font-semibold text-muted-foreground">Queries</h4>
          <ol className="mt-1 list-decimal space-y-0.5 pl-5">
            {summary.queries.map((q, i) => (
              <li key={`${i}-${q}`}>{q}</li>
            ))}
          </ol>
        </div>
      ) : null}
      {summary.hyde_document ? (
        <div>
          <h4 className="text-xs font-semibold text-muted-foreground">Hypothetical document</h4>
          <p className="mt-1 rounded-md bg-muted p-2 text-xs whitespace-pre-wrap">
            {summary.hyde_document}
          </p>
        </div>
      ) : null}
      <ul className="flex flex-col gap-0.5 text-xs">
        {hits("Vector hits per query", summary.vector_hits)}
        {hits("Keyword hits per query", summary.keyword_hits)}
        {summary.count !== undefined ? <li>Candidates: {summary.count}</li> : null}
        {summary.relevant_count !== undefined ? (
          <li>Relevant chunks: {summary.relevant_count}</li>
        ) : null}
        {summary.rewrites !== undefined ? <li>Rewrites so far: {summary.rewrites}</li> : null}
        {summary.answer_chars !== undefined ? (
          <li>
            Answer: {summary.answer_chars} characters, {summary.citations ?? 0} citations
          </li>
        ) : null}
        {summary.note ? <li className="text-muted-foreground">{summary.note}</li> : null}
      </ul>
      {summary.groundedness !== undefined ? (
        <div className="flex items-center gap-2 text-xs">
          Groundedness
          <Badge tone={groundednessTone(summary.groundedness)}>
            {formatScore(summary.groundedness)} · {summary.grounded ? "grounded" : "weak"}
          </Badge>
        </div>
      ) : null}
      {summary.top && summary.top.length > 0 ? (
        <CandidatesTable rows={summary.top} caption="Top candidates" />
      ) : null}
    </div>
  );
}

/** Details of the selected stage: what it does and what it produced in the latest run. */
export function StageDetails({
  node,
  run,
  onClose,
}: {
  node: TopologyNode;
  run: NodeRunState;
  onClose: () => void;
}) {
  return (
    <section
      aria-label={`Stage details: ${node.label}`}
      className="flex flex-col gap-3 border-t border-border p-4"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">
            {node.label} <span className="font-mono text-xs text-muted-foreground">{node.id}</span>
          </h3>
          <p className="text-xs text-muted-foreground">
            {node.technique ? `${node.technique} — ` : ""}
            {node.description}
          </p>
        </div>
        <Button variant="ghost" size="icon" aria-label="Close stage details" onClick={onClose}>
          <X />
        </Button>
      </div>
      {run.status === "idle" ? (
        <p className="text-xs text-muted-foreground">
          Run the pipeline to see what this stage did.
        </p>
      ) : (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge
            tone={run.status === "done" ? "success" : run.status === "failed" ? "danger" : "info"}
          >
            {run.status}
          </Badge>
          {run.durationMs !== null ? <span>{formatDuration(run.durationMs)}</span> : null}
          {run.runs > 1 ? <span>ran {run.runs}× (rewrite loop)</span> : null}
        </div>
      )}
      {run.error ? (
        <p role="alert" className="text-xs text-danger">
          {run.error}
        </p>
      ) : null}
      {run.summary ? <SummaryView summary={run.summary} /> : null}
    </section>
  );
}
