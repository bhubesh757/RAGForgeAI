import { useState, type FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { useGenerateFlow } from "@/hooks/useAi";
import { useKnowledgeBases } from "@/hooks/useKnowledgeBases";
import { errorMessage } from "@/services/http";

const EXAMPLES = [
  "Answer questions from my knowledge base and cite sources",
  "Route support tickets to billing or technical agents",
  "Summarize a document, then translate the summary to French",
];

interface GenerateFlowDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
  onOpenFlow: (flowId: string) => void;
}

/** Describe a flow in plain language; the AI builds and validates a graph. */
export function GenerateFlowDialog({
  open,
  onOpenChange,
  projectId,
  onOpenFlow,
}: GenerateFlowDialogProps) {
  const kbs = useKnowledgeBases(projectId);
  const generate = useGenerateFlow(projectId);
  const [prompt, setPrompt] = useState("");
  const [name, setName] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const result = generate.data;

  const toggle = (id: string) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!prompt.trim()) return;
    generate.mutate({
      prompt: prompt.trim(),
      knowledge_base_ids: selected,
      ...(name.trim() ? { name: name.trim() } : {}),
      create: true,
    });
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Generate flow with AI"
      description="Describe what the flow should do. The result is validated and saved as a new flow."
      className="max-w-2xl"
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field id="gen-flow-prompt" label="What should the flow do?">
          <Textarea
            id="gen-flow-prompt"
            rows={4}
            maxLength={4000}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />
        </Field>
        <div className="flex flex-wrap gap-1" aria-label="Examples">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => setPrompt(ex)}
              className="rounded-full border border-border px-2 py-0.5 text-xs hover:bg-muted"
            >
              {ex}
            </button>
          ))}
        </div>
        {kbs.data && kbs.data.length > 0 ? (
          <fieldset className="flex flex-col gap-1">
            <legend className="text-sm font-medium">Knowledge bases to use</legend>
            {kbs.data.map((kb) => (
              <label key={kb.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={selected.includes(kb.id)}
                  onChange={() => toggle(kb.id)}
                />
                {kb.name}
              </label>
            ))}
          </fieldset>
        ) : null}
        <Field id="gen-flow-name" label="Flow name (optional)">
          <Input
            id="gen-flow-name"
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        {generate.error ? (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(generate.error)}
          </p>
        ) : null}
        {result ? (
          <div
            className="flex flex-col gap-2 rounded-md border border-border p-3"
            aria-live="polite"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{result.name}</span>
              <Badge>{result.graph.nodes.length} nodes</Badge>
              <Badge tone="info">
                {result.provider} · {result.model}
              </Badge>
            </div>
            <p className="text-sm whitespace-pre-wrap">{result.explanation}</p>
            {result.issues.length > 0 ? (
              <ul aria-label="Validation issues" className="flex flex-col gap-1 text-sm">
                {result.issues.map((issue, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <Badge tone={issue.severity === "error" ? "danger" : "warning"}>
                      {issue.severity}
                    </Badge>
                    <span>{issue.message}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-success">No validation issues.</p>
            )}
          </div>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Close
          </Button>
          {result?.flow ? (
            <Button onClick={() => onOpenFlow(result.flow!.id)}>Open in builder</Button>
          ) : null}
          <Button
            type="submit"
            variant={result?.flow ? "secondary" : "primary"}
            disabled={!prompt.trim() || generate.isPending}
          >
            {generate.isPending ? "Generating…" : result ? "Regenerate" : "Generate"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
