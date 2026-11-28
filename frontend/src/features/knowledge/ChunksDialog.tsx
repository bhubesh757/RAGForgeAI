import { Dialog } from "@/components/ui/dialog";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { useChunks } from "@/hooks/useKnowledgeBases";
import type { KbDocument } from "@/types/api";

interface ChunksDialogProps {
  projectId: string;
  kbId: string;
  document: KbDocument | null;
  onClose: () => void;
}

/** Inspect the stored chunks of one document (content, offsets, metadata). */
export function ChunksDialog({ projectId, kbId, document, onClose }: ChunksDialogProps) {
  const chunks = useChunks(projectId, kbId, document?.id ?? null);
  return (
    <Dialog
      open={document !== null}
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={document ? `Chunks · ${document.filename}` : "Chunks"}
      description={document ? `${document.chunk_count} chunks` : undefined}
      className="max-w-3xl"
    >
      {chunks.isLoading ? <LoadingState label="Loading chunks" /> : null}
      {chunks.error ? (
        <ErrorState error={chunks.error} onRetry={() => void chunks.refetch()} />
      ) : null}
      {chunks.data?.length === 0 ? (
        <p className="text-sm text-muted-foreground">This document has no chunks.</p>
      ) : null}
      <ol className="space-y-3">
        {chunks.data?.map((chunk) => (
          <li key={chunk.id} className="rounded-md border border-border p-3">
            <div className="mb-1 flex flex-wrap gap-x-3 text-xs text-muted-foreground">
              <span className="font-medium text-foreground">#{chunk.chunk_index}</span>
              <span>
                chars {chunk.char_start}–{chunk.char_end}
              </span>
              {Object.keys(chunk.metadata).length > 0 ? (
                <span className="font-mono">{JSON.stringify(chunk.metadata)}</span>
              ) : null}
            </div>
            <p className="text-sm whitespace-pre-wrap">{chunk.content}</p>
          </li>
        ))}
      </ol>
    </Dialog>
  );
}
