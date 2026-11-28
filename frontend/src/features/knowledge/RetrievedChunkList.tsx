import { Badge } from "@/components/ui/badge";
import { formatScore } from "@/lib/format";
import type { RetrievedChunk } from "@/types/api";

/** Ranked retrieval results with scores and source references. */
export function RetrievedChunkList({ chunks }: { chunks: RetrievedChunk[] }) {
  if (chunks.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No chunks matched (check the score threshold and filters).
      </p>
    );
  }
  return (
    <ol className="space-y-3">
      {chunks.map((chunk, index) => (
        <li key={chunk.chunk_id} className="rounded-md border border-border p-3">
          <div className="mb-1 flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold">#{index + 1}</span>
            <Badge tone="info">score {formatScore(chunk.score)}</Badge>
            <span className="font-medium">{chunk.document_name}</span>
            <span className="text-muted-foreground">chunk {chunk.chunk_index}</span>
          </div>
          <p className="text-sm whitespace-pre-wrap">{chunk.content}</p>
          {Object.keys(chunk.metadata).length > 0 ? (
            <p className="mt-1 font-mono text-xs text-muted-foreground">
              {JSON.stringify(chunk.metadata)}
            </p>
          ) : null}
        </li>
      ))}
    </ol>
  );
}
