import { LayoutTemplate } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useCreateFlowFromTemplate, useFlowTemplates } from "@/hooks/useFlowTemplates";
import { useKnowledgeBases } from "@/hooks/useKnowledgeBases";
import { cn } from "@/lib/cn";
import { errorMessage } from "@/services/http";
import type { Flow } from "@/types/api";

interface TemplateGalleryDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
  onCreated: (flow: Flow) => void;
}

/** Pick a flow template (e.g. multi-agent RAG), optionally bind a knowledge base, and create. */
export function TemplateGalleryDialog({
  open,
  onOpenChange,
  projectId,
  onCreated,
}: TemplateGalleryDialogProps) {
  const templates = useFlowTemplates(open);
  const knowledgeBases = useKnowledgeBases(projectId);
  const create = useCreateFlowFromTemplate(projectId);
  const [templateId, setTemplateId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [kbId, setKbId] = useState("");
  const selected = templates.data?.find((t) => t.id === templateId);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!templateId) return;
    create.mutate(
      {
        template_id: templateId,
        ...(name.trim() ? { name: name.trim() } : {}),
        ...(kbId ? { knowledge_base_id: kbId } : {}),
      },
      { onSuccess: onCreated },
    );
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="New flow from template"
      description="Start from a working example, then customize it in the builder."
      className="max-w-3xl"
    >
      {templates.isLoading ? <LoadingState label="Loading templates" /> : null}
      {templates.error ? (
        <ErrorState error={templates.error} onRetry={() => void templates.refetch()} />
      ) : null}
      {templates.data?.length === 0 ? (
        <EmptyState
          icon={<LayoutTemplate />}
          title="No templates available"
          description="The server did not provide any flow templates."
        />
      ) : null}
      {templates.data && templates.data.length > 0 ? (
        <form onSubmit={submit} className="flex flex-col gap-4">
          <ul aria-label="Templates" className="grid gap-3 sm:grid-cols-2">
            {templates.data.map((t) => {
              const active = t.id === templateId;
              return (
                <li key={t.id}>
                  <button
                    type="button"
                    aria-pressed={active}
                    onClick={() => setTemplateId(t.id)}
                    className={cn(
                      "flex h-full w-full flex-col gap-2 rounded-lg border p-3 text-left transition-colors hover:bg-muted",
                      active ? "border-primary ring-2 ring-primary/30" : "border-border",
                    )}
                  >
                    <span className="font-medium">{t.name}</span>
                    <span className="text-sm text-muted-foreground">{t.description}</span>
                    <span className="mt-auto flex flex-wrap gap-1">
                      <Badge>{t.node_count} nodes</Badge>
                      {t.tags.map((tag) => (
                        <Badge key={tag} tone="info">
                          {tag}
                        </Badge>
                      ))}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="template-flow-name" label="Flow name" hint="Defaults to the template name.">
              <Input
                id="template-flow-name"
                aria-describedby="template-flow-name-desc"
                maxLength={200}
                placeholder={selected?.name}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </Field>
            <Field
              id="template-kb"
              label="Knowledge base (optional)"
              hint="Pre-fills the template's knowledge base nodes."
            >
              <Select
                id="template-kb"
                aria-describedby="template-kb-desc"
                value={kbId}
                onChange={(e) => setKbId(e.target.value)}
              >
                <option value="">None — choose later</option>
                {knowledgeBases.data?.map((kb) => (
                  <option key={kb.id} value={kb.id}>
                    {kb.name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          {create.error ? (
            <p role="alert" className="text-sm text-danger">
              {errorMessage(create.error)}
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={!templateId || create.isPending}>
              {create.isPending ? "Creating…" : "Create flow"}
            </Button>
          </div>
        </form>
      ) : null}
    </Dialog>
  );
}
