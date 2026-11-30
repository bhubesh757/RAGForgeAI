import { Badge } from "@/components/ui/badge";
import { groundednessTone, splitCitations } from "@/features/pipelines/compare";
import { FoundByBadges } from "@/features/pipelines/StageDetails";
import { formatDuration, formatScore } from "@/lib/format";
import type { PipelineRunResult } from "@/types/pipelines";

/** Answer text with `[n]` markers rendered as citation chips. */
export function AnswerText({ answer }: { answer: string }) {
  return (
    <p className="text-sm whitespace-pre-wrap">
      {splitCitations(answer).map((part, i) =>
        part.kind === "text" ? (
          <span key={i}>{part.text}</span>
        ) : (
          <sup key={i} className="mx-0.5">
            <a
              href={`#pipeline-source-${part.label}`}
              className="rounded bg-accent px-1 text-[10px] font-semibold text-accent-foreground"
              aria-label={`Source ${part.label}`}
            >
              {part.label}
            </a>
          </sup>
        ),
      )}
    </p>
  );
}

/** Provider/model, duration, rewrites and groundedness badges. */
export function RunBadges({ result }: { result: PipelineRunResult }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Badge>
        {result.provider} · {result.model}
      </Badge>
      <Badge>{formatDuration(result.duration_ms)}</Badge>
      <Badge>
        {result.rewrites} rewrite{result.rewrites === 1 ? "" : "s"}
      </Badge>
      {result.groundedness !== null ? (
        <Badge tone={groundednessTone(result.groundedness)}>
          groundedness {formatScore(result.groundedness)}
        </Badge>
      ) : null}
      {result.finish_reason && result.finish_reason !== "stop" ? (
        <Badge tone="warning">finish: {result.finish_reason}</Badge>
      ) : null}
    </div>
  );
}

/** Final answer, citations and the context documents of a run. */
export function RunResults({ result }: { result: PipelineRunResult }) {
  return (
    <section aria-label="Run result" className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">Answer</h3>
        <AnswerText answer={result.answer} />
        <RunBadges result={result} />
      </div>

      {result.citations.length > 0 ? (
        <div>
          <h3 className="mb-1 text-sm font-semibold">Citations</h3>
          <ol className="space-y-1.5">
            {result.citations.map((c) => (
              <li
                key={`${c.label}-${c.chunk_id}`}
                id={`pipeline-source-${c.label}`}
                className="text-xs"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone="info">[{c.label}]</Badge>
                  <span className="font-medium">{c.document_name}</span>
                  <span className="text-muted-foreground">
                    chunk {c.chunk_index} · score {formatScore(c.score)}
                  </span>
                </div>
                <p className="mt-0.5 line-clamp-3 text-muted-foreground">{c.excerpt}</p>
              </li>
            ))}
          </ol>
        </div>
      ) : null}

      {result.queries.length > 1 ? (
        <div>
          <h3 className="mb-1 text-sm font-semibold">Queries used</h3>
          <ul className="list-disc pl-5 text-xs">
            {result.queries.map((q, i) => (
              <li key={`${i}-${q}`}>{q}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <div>
        <h3 className="mb-1 text-sm font-semibold">
          Context documents ({result.documents.length})
        </h3>
        {result.documents.length === 0 ? (
          <p className="text-xs text-muted-foreground">No chunks reached the LLM.</p>
        ) : (
          <ol className="space-y-2">
            {result.documents.map((doc, i) => (
              <li key={doc.chunk_id} className="rounded-md border border-border p-2 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-semibold">{i + 1}.</span>
                  <span className="font-medium">{doc.document_name}</span>
                  <span className="text-muted-foreground">
                    chunk {doc.chunk_index} · score {formatScore(doc.score)}
                  </span>
                  <FoundByBadges foundBy={doc.found_by} />
                </div>
                <p className="mt-1 line-clamp-3 text-muted-foreground">{doc.excerpt}</p>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}
