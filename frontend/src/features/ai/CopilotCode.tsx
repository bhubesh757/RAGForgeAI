import { Download } from "lucide-react";
import { useState } from "react";

import { CodeBlock } from "@/components/CodeBlock";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select, Textarea } from "@/components/ui/input";
import { useGenerateCode, usePipelinePresets } from "@/hooks/useAi";
import { downloadText } from "@/lib/download";
import { errorMessage } from "@/services/http";

/** Generate LangGraph pipeline Python code from a prompt. */
export function CopilotCode({ projectId }: { projectId: string }) {
  const presets = usePipelinePresets();
  const generate = useGenerateCode(projectId);
  const [prompt, setPrompt] = useState("");
  const [presetId, setPresetId] = useState("");
  const preset = presets.data?.find((p) => p.id === presetId);

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
      <p className="text-sm text-muted-foreground">
        Describe a RAG pipeline and get Python (LangGraph) code. The code is generated for you to
        copy or download — it is not executed on the server.
      </p>
      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (!prompt.trim()) return;
          generate.mutate({ prompt: prompt.trim(), ...(preset ? { spec: preset.spec } : {}) });
        }}
      >
        <Field id="code-prompt" label="What should the pipeline do?">
          <Textarea
            id="code-prompt"
            rows={4}
            maxLength={4000}
            placeholder="Hybrid search with BM25 reranking and a groundedness check"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />
        </Field>
        <Field id="code-preset" label="Start from a pipeline preset (optional)">
          <Select id="code-preset" value={presetId} onChange={(e) => setPresetId(e.target.value)}>
            <option value="">None</option>
            {presets.data?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
        </Field>
        <Button
          type="submit"
          disabled={!prompt.trim() || generate.isPending}
          className="self-start"
        >
          {generate.isPending ? "Generating…" : "Generate code"}
        </Button>
      </form>
      {generate.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(generate.error)}
        </p>
      ) : null}
      {generate.data ? (
        <div className="flex flex-col gap-2" aria-live="polite">
          <p className="text-sm whitespace-pre-wrap">{generate.data.explanation}</p>
          <CodeBlock code={generate.data.code} label="generated code" />
          <Button
            variant="secondary"
            size="sm"
            className="self-start"
            onClick={() => downloadText("pipeline.py", generate.data.code, "text/x-python")}
          >
            <Download /> Download .py
          </Button>
        </div>
      ) : null}
    </div>
  );
}
