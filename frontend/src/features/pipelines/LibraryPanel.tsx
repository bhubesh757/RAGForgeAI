import { Sparkles, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Textarea } from "@/components/ui/input";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { useDeletePipeline, useGeneratePipeline } from "@/hooks/usePipelines";
import { cn } from "@/lib/cn";
import { errorMessage } from "@/services/http";
import type { GeneratePipelineResult } from "@/types/ai";
import type { CodePipeline, PipelinePreset } from "@/types/pipelines";

interface PresetGalleryProps {
  presets: PipelinePreset[] | undefined;
  isLoading: boolean;
  error: unknown;
  activeId: string | null;
  onRetry: () => void;
  onSelect: (preset: PipelinePreset) => void;
}

/** Gallery of documented technique presets. */
export function PresetGallery({
  presets,
  isLoading,
  error,
  activeId,
  onRetry,
  onSelect,
}: PresetGalleryProps) {
  if (isLoading) return <LoadingState label="Loading presets" />;
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  return (
    <ul className="flex flex-col gap-2" aria-label="Presets">
      {(presets ?? []).map((preset) => (
        <li key={preset.id}>
          <button
            type="button"
            aria-pressed={activeId === preset.id}
            onClick={() => onSelect(preset)}
            className={cn(
              "w-full rounded-md border p-2.5 text-left transition-colors hover:bg-muted",
              activeId === preset.id ? "border-primary bg-accent/40" : "border-border",
            )}
          >
            <span className="block text-sm font-semibold">{preset.name}</span>
            <span className="mt-0.5 block text-xs text-muted-foreground">{preset.description}</span>
            <span className="mt-1.5 flex flex-wrap gap-1">
              {preset.techniques.map((t) => (
                <Badge key={t} tone="info">
                  {t}
                </Badge>
              ))}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

interface SavedPipelinesProps {
  projectId: string;
  pipelines: CodePipeline[] | undefined;
  isLoading: boolean;
  error: unknown;
  activeId: string | null;
  onRetry: () => void;
  onSelect: (pipeline: CodePipeline) => void;
  onDeleted: (id: string) => void;
}

/** The project's saved pipelines (select / delete). */
export function SavedPipelines({
  projectId,
  pipelines,
  isLoading,
  error,
  activeId,
  onRetry,
  onSelect,
  onDeleted,
}: SavedPipelinesProps) {
  const remove = useDeletePipeline(projectId);
  const [pending, setPending] = useState<CodePipeline | null>(null);

  if (isLoading) return <LoadingState label="Loading pipelines" />;
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  if (!pipelines || pipelines.length === 0) {
    return (
      <p className="text-xs text-muted-foreground">
        No saved pipelines yet. Pick a preset, tune it and press Save.
      </p>
    );
  }

  return (
    <>
      <ul className="flex flex-col gap-1" aria-label="Saved pipelines">
        {pipelines.map((pipeline) => (
          <li
            key={pipeline.id}
            className={cn(
              "flex items-center gap-1 rounded-md border",
              activeId === pipeline.id ? "border-primary bg-accent/40" : "border-transparent",
            )}
          >
            <button
              type="button"
              aria-pressed={activeId === pipeline.id}
              onClick={() => onSelect(pipeline)}
              className="min-w-0 flex-1 rounded-md px-2 py-1.5 text-left hover:bg-muted"
            >
              <span className="block truncate text-sm font-medium">{pipeline.name}</span>
              {pipeline.description ? (
                <span className="block truncate text-xs text-muted-foreground">
                  {pipeline.description}
                </span>
              ) : null}
            </button>
            <Button
              variant="ghost"
              size="icon"
              aria-label={`Delete ${pipeline.name}`}
              onClick={() => {
                remove.reset();
                setPending(pipeline);
              }}
            >
              <Trash2 />
            </Button>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(open) => !open && setPending(null)}
        title="Delete pipeline?"
        description={`"${pending?.name ?? ""}" will be deleted. Flows that use it will stop working.`}
        confirmLabel="Delete"
        pending={remove.isPending}
        error={remove.error}
        onConfirm={() => {
          if (!pending) return;
          remove.mutate(pending.id, {
            onSuccess: () => {
              onDeleted(pending.id);
              setPending(null);
            },
          });
        }}
      />
    </>
  );
}

interface GeneratePanelProps {
  projectId: string;
  knowledgeBaseId: string | null;
  onGenerated: (result: GeneratePipelineResult) => void;
}

/** "Generate with AI": describe the pipeline, get a spec back. */
export function GeneratePanel({ projectId, knowledgeBaseId, onGenerated }: GeneratePanelProps) {
  const generate = useGeneratePipeline(projectId);
  const [prompt, setPrompt] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (prompt.trim() === "") return;
    generate.mutate(
      { prompt: prompt.trim(), knowledge_base_id: knowledgeBaseId },
      { onSuccess: onGenerated },
    );
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      <Field id="pipeline-ai-prompt" label="Describe your pipeline">
        <Textarea
          id="pipeline-ai-prompt"
          rows={3}
          maxLength={4000}
          placeholder="e.g. Product manuals full of SKUs; answers must be well grounded."
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
        />
      </Field>
      <Button
        type="submit"
        variant="secondary"
        disabled={generate.isPending || prompt.trim() === ""}
      >
        <Sparkles aria-hidden /> {generate.isPending ? "Generating…" : "Generate with AI"}
      </Button>
      {generate.error ? (
        <p role="alert" className="text-xs text-danger">
          {errorMessage(generate.error)}
        </p>
      ) : null}
      {generate.data ? (
        <div className="rounded-md border border-border bg-muted/50 p-2 text-xs" aria-live="polite">
          <div className="mb-1 flex flex-wrap items-center gap-1">
            <span className="font-semibold">{generate.data.name}</span>
            <Badge>
              {generate.data.provider} · {generate.data.model}
            </Badge>
          </div>
          <p className="whitespace-pre-wrap text-muted-foreground">{generate.data.explanation}</p>
        </div>
      ) : null}
    </form>
  );
}
