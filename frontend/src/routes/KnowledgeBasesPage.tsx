import { BookOpen, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { NameDescriptionDialog } from "@/components/NameDescriptionDialog";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import {
  DEFAULT_CHUNK_OVERLAP,
  DEFAULT_CHUNK_SIZE,
  MAX_CHUNK_OVERLAP,
  MAX_CHUNK_SIZE,
  MIN_CHUNK_SIZE,
} from "@/config/constants";
import { useEmbeddingProviders, useProjectProviders } from "@/hooks/useCatalog";
import {
  useCreateKnowledgeBase,
  useDeleteKnowledgeBase,
  useKnowledgeBases,
} from "@/hooks/useKnowledgeBases";
import { errorMessage } from "@/services/http";

/** List and create knowledge bases (chunking + embedding provider chosen at creation). */
export function KnowledgeBasesPage() {
  const { projectId = "" } = useParams();
  const kbs = useKnowledgeBases(projectId);
  const providers = useEmbeddingProviders();
  // Project-aware status: a provider counts as configured when the project or user has a key.
  const projectProviders = useProjectProviders(projectId);
  const projectConfigured = new Map(
    (projectProviders.data?.embedding ?? []).map((p) => [p.id, p.configured]),
  );
  const create = useCreateKnowledgeBase(projectId);
  const remove = useDeleteKnowledgeBase(projectId);
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [chunkSize, setChunkSize] = useState(DEFAULT_CHUNK_SIZE);
  const [chunkOverlap, setChunkOverlap] = useState(DEFAULT_CHUNK_OVERLAP);
  const [provider, setProvider] = useState("");

  const overlapError =
    chunkOverlap >= chunkSize ? "Overlap must be smaller than chunk size." : null;

  const createButton = (
    <Button onClick={() => setOpen(true)}>
      <Plus /> New knowledge base
    </Button>
  );

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <PageHeader
        title="Knowledge bases"
        description="Upload documents; they are parsed, chunked, embedded and indexed by the worker."
        actions={createButton}
      />
      {remove.error ? (
        <p role="alert" className="mb-4 text-sm text-danger">
          {errorMessage(remove.error)}
        </p>
      ) : null}
      {kbs.isLoading ? <LoadingState label="Loading knowledge bases" /> : null}
      {kbs.error ? <ErrorState error={kbs.error} onRetry={() => void kbs.refetch()} /> : null}
      {kbs.data?.length === 0 ? (
        <EmptyState
          icon={<BookOpen />}
          title="No knowledge bases"
          description="Create a knowledge base, then upload PDF, TXT, Markdown, DOCX or CSV files."
          action={createButton}
        />
      ) : null}
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {kbs.data?.map((kb) => (
          <li key={kb.id}>
            <Card className="flex h-full flex-col">
              <Link to={kb.id} className="flex flex-1 flex-col gap-2 p-4">
                <span className="font-semibold">{kb.name}</span>
                <span className="line-clamp-2 text-sm text-muted-foreground">
                  {kb.description || "No description"}
                </span>
                <span className="mt-auto flex flex-wrap gap-2">
                  <Badge>{kb.document_count} docs</Badge>
                  <Badge>{kb.chunk_count} chunks</Badge>
                  <Badge tone="info">
                    {kb.embedding_provider} · {kb.embedding_model}
                  </Badge>
                </span>
              </Link>
              <div className="flex justify-end border-t border-border p-2">
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete knowledge base ${kb.name}`}
                  disabled={remove.isPending}
                  onClick={() => {
                    if (
                      window.confirm(`Delete “${kb.name}” with all documents, chunks and vectors?`)
                    )
                      remove.mutate(kb.id);
                  }}
                >
                  <Trash2 /> Delete
                </Button>
              </div>
            </Card>
          </li>
        ))}
      </ul>
      <NameDescriptionDialog
        key={open ? "open" : "closed"}
        open={open}
        onOpenChange={setOpen}
        title="New knowledge base"
        submitLabel="Create knowledge base"
        pending={create.isPending}
        error={create.error}
        onSubmit={(values) => {
          if (overlapError) return;
          create.mutate(
            {
              ...values,
              chunk_size: chunkSize,
              chunk_overlap: chunkOverlap,
              embedding_provider: provider || undefined,
            },
            {
              onSuccess: (kb) => {
                setOpen(false);
                navigate(kb.id);
              },
            },
          );
        }}
      >
        <div className="grid grid-cols-2 gap-3">
          <Field id="chunk-size" label="Chunk size (chars)">
            <Input
              id="chunk-size"
              type="number"
              min={MIN_CHUNK_SIZE}
              max={MAX_CHUNK_SIZE}
              required
              value={chunkSize}
              onChange={(e) => setChunkSize(Number(e.target.value))}
            />
          </Field>
          <Field id="chunk-overlap" label="Overlap (chars)" error={overlapError}>
            <Input
              id="chunk-overlap"
              type="number"
              min={0}
              max={MAX_CHUNK_OVERLAP}
              required
              aria-invalid={overlapError ? true : undefined}
              aria-describedby="chunk-overlap-desc"
              value={chunkOverlap}
              onChange={(e) => setChunkOverlap(Number(e.target.value))}
            />
          </Field>
        </div>
        <Field
          id="embedding-provider"
          label="Embedding provider"
          hint="Cannot be changed after documents are indexed."
        >
          <Select
            id="embedding-provider"
            aria-describedby="embedding-provider-desc"
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
          >
            <option value="">Server default</option>
            {providers.data?.map((p) => {
              const configured = projectConfigured.get(p.id) ?? p.configured;
              return (
                <option key={p.id} value={p.id} disabled={!configured}>
                  {p.display_name} ({p.model}, {p.dimension}d){p.local_demo ? " · local demo" : ""}
                  {configured ? "" : " · not configured"}
                </option>
              );
            })}
          </Select>
        </Field>
      </NameDescriptionDialog>
    </div>
  );
}
