import { Eye, FileUp, RefreshCw, Trash2 } from "lucide-react";
import { useRef, useState, type ChangeEvent, type DragEvent } from "react";

import { StatusBadge } from "@/components/StatusBadge";
import { SourceUrlLink } from "@/features/sources/SourceUrlLink";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { ALLOWED_UPLOAD_EXTENSIONS, MAX_UPLOAD_BYTES } from "@/config/constants";
import { ChunksDialog } from "@/features/knowledge/ChunksDialog";
import { uploadProblem } from "@/features/knowledge/uploadValidation";
import {
  useDeleteDocument,
  useDocuments,
  useReindexDocument,
  useUploadDocument,
} from "@/hooks/useKnowledgeBases";
import { cn } from "@/lib/cn";
import { formatBytes, formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { KbDocument } from "@/types/api";

/** Upload area and document table with status, chunk preview, reindex/retry and delete. */
export function DocumentsPanel({ projectId, kbId }: { projectId: string; kbId: string }) {
  const documents = useDocuments(projectId, kbId);
  const upload = useUploadDocument(projectId, kbId);
  const reindex = useReindexDocument(projectId, kbId);
  const remove = useDeleteDocument(projectId, kbId);
  const [problems, setProblems] = useState<string[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [inspecting, setInspecting] = useState<KbDocument | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const uploadFiles = async (files: File[]) => {
    const messages: string[] = [];
    for (const file of files) {
      const problem = uploadProblem(file);
      if (problem) {
        messages.push(problem);
        continue;
      }
      try {
        await upload.mutateAsync(file);
      } catch (error) {
        messages.push(`${file.name}: ${errorMessage(error)}`);
      }
    }
    setProblems(messages);
  };

  const onPick = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    void uploadFiles(files);
  };

  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    setDragOver(false);
    void uploadFiles(Array.from(event.dataTransfer.files));
  };

  const actionError = reindex.error ?? remove.error;

  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
        className={cn(
          "flex flex-col items-center gap-2 rounded-lg border-2 border-dashed p-6 text-center",
          dragOver ? "border-primary bg-accent" : "border-border",
        )}
      >
        <FileUp className="size-6 text-muted-foreground" aria-hidden />
        <p className="text-sm">Drop files here or</p>
        <Button
          variant="secondary"
          size="sm"
          disabled={upload.isPending}
          onClick={() => fileInput.current?.click()}
        >
          {upload.isPending ? "Uploading…" : "Choose files"}
        </Button>
        <input
          ref={fileInput}
          type="file"
          multiple
          accept={ALLOWED_UPLOAD_EXTENSIONS.join(",")}
          className="hidden"
          aria-label="Upload documents"
          onChange={onPick}
        />
        <p className="text-xs text-muted-foreground">
          {ALLOWED_UPLOAD_EXTENSIONS.join(", ")} · up to {formatBytes(MAX_UPLOAD_BYTES)}
        </p>
      </div>

      {problems.length > 0 ? (
        <ul
          role="alert"
          className="space-y-1 rounded-md border border-danger/40 bg-danger/5 p-3 text-sm text-danger"
        >
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      ) : null}
      {actionError ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(actionError)}
        </p>
      ) : null}

      {documents.isLoading ? <LoadingState label="Loading documents" /> : null}
      {documents.error ? (
        <ErrorState error={documents.error} onRetry={() => void documents.refetch()} />
      ) : null}
      {documents.data?.length === 0 ? (
        <EmptyState
          title="No documents yet"
          description="Upload a document to start ingestion. Status updates automatically."
        />
      ) : null}
      {documents.data && documents.data.length > 0 ? (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-sm">
            <thead className="border-b border-border text-left text-xs text-muted-foreground">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium">
                  File
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Status
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Size
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Chunks
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Indexed
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {documents.data.map((doc) => (
                <tr key={doc.id} className="align-top">
                  <td className="px-3 py-2">
                    <div className="font-medium break-all">{doc.filename}</div>
                    <div className="text-xs text-muted-foreground">{doc.content_type}</div>
                    <SourceUrlLink url={doc.source_url} />
                    {doc.status === "failed" && doc.error_message ? (
                      <div className="mt-1 text-xs text-danger">{doc.error_message}</div>
                    ) : null}
                    {Object.keys(doc.metadata).length > 0 ? (
                      <details className="mt-1 text-xs">
                        <summary className="cursor-pointer text-muted-foreground">Metadata</summary>
                        <pre className="mt-1 font-mono whitespace-pre-wrap">
                          {JSON.stringify(doc.metadata, null, 2)}
                        </pre>
                      </details>
                    ) : null}
                  </td>
                  <td className="px-3 py-2">
                    <StatusBadge status={doc.status} />
                  </td>
                  <td className="px-3 py-2 tabular-nums">{formatBytes(doc.size_bytes)}</td>
                  <td className="px-3 py-2 tabular-nums">{doc.chunk_count}</td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {formatDateTime(doc.indexed_at)}
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex justify-end gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`View chunks of ${doc.filename}`}
                        disabled={doc.chunk_count === 0}
                        onClick={() => setInspecting(doc)}
                      >
                        <Eye />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`${doc.status === "failed" ? "Retry" : "Reindex"} ${doc.filename}`}
                        title={doc.status === "failed" ? "Retry ingestion" : "Reindex"}
                        disabled={
                          (doc.status !== "indexed" && doc.status !== "failed") || reindex.isPending
                        }
                        onClick={() => reindex.mutate(doc.id)}
                      >
                        <RefreshCw />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Delete ${doc.filename}`}
                        disabled={remove.isPending}
                        onClick={() => {
                          if (window.confirm(`Delete ${doc.filename} with its chunks and vectors?`))
                            remove.mutate(doc.id);
                        }}
                      >
                        <Trash2 />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <ChunksDialog
        projectId={projectId}
        kbId={kbId}
        document={inspecting}
        onClose={() => setInspecting(null)}
      />
    </div>
  );
}
