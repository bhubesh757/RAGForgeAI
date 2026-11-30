import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { ACCOUNT_API_KEYS_PATH, MAX_TOP_K } from "@/config/constants";
import {
  buildEvalRunRequest,
  initialRunForm,
  type RunFormState,
} from "@/features/evaluation/runRequest";
import { useCreateEvalRun } from "@/hooks/useEvaluations";
import { useFlowVersions, useFlows } from "@/hooks/useFlows";
import { useKnowledgeBases } from "@/hooks/useKnowledgeBases";
import { usePipelinePresets, usePipelines } from "@/hooks/usePipelines";
import { errorMessage } from "@/services/http";
import type { EvalDataset, EvalRun } from "@/types/evaluation";

interface RunDialogProps {
  projectId: string;
  dataset: EvalDataset;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onStarted: (run: EvalRun) => void;
}

/** "Run evaluation": pick a flow (+ version) or a code pipeline (+ KB), top k and the LLM judge. */
export function RunDialog({ projectId, dataset, open, onOpenChange, onStarted }: RunDialogProps) {
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Run evaluation"
      description={`Ask every question in “${dataset.name}” and score the answers.`}
    >
      {open ? (
        <RunForm
          projectId={projectId}
          dataset={dataset}
          onCancel={() => onOpenChange(false)}
          onStarted={onStarted}
        />
      ) : null}
    </Dialog>
  );
}

function RunForm({
  projectId,
  dataset,
  onCancel,
  onStarted,
}: {
  projectId: string;
  dataset: EvalDataset;
  onCancel: () => void;
  onStarted: (run: EvalRun) => void;
}) {
  const flows = useFlows(projectId);
  const pipelines = usePipelines(projectId);
  const presets = usePipelinePresets();
  const knowledgeBases = useKnowledgeBases(projectId);
  const createRun = useCreateEvalRun(projectId);
  const [form, setForm] = useState<RunFormState>(initialRunForm);
  const [validation, setValidation] = useState<string | null>(null);

  const flowList = flows.data ?? [];
  const flowId = form.flowId || flowList[0]?.id || "";
  const selectedFlow = flowList.find((f) => f.id === flowId);
  const versions = useFlowVersions(projectId, flowId, form.targetKind === "flow" && flowId !== "");

  const pipelineList = pipelines.data ?? [];
  const presetList = presets.data ?? [];
  const pipelineSource =
    form.pipelineSource ||
    (pipelineList[0]
      ? `saved:${pipelineList[0].id}`
      : presetList[0]
        ? `preset:${presetList[0].id}`
        : "");
  const savedPipeline = pipelineSource.startsWith("saved:")
    ? pipelineList.find((p) => `saved:${p.id}` === pipelineSource)
    : undefined;
  const kbs = knowledgeBases.data ?? [];
  const pipelineHasKb = Boolean(savedPipeline?.knowledge_base_id);
  const knowledgeBaseId =
    form.knowledgeBaseId || (pipelineHasKb || pipelineSource === "" ? "" : (kbs[0]?.id ?? ""));

  const update = (patch: Partial<RunFormState>) => {
    setValidation(null);
    setForm((current) => ({ ...current, ...patch }));
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const built = buildEvalRunRequest(
      dataset.id,
      { ...form, flowId, pipelineSource, knowledgeBaseId },
      { pipelines: pipelineList, presets: presetList },
    );
    if (!built.ok) {
      setValidation(built.error);
      return;
    }
    createRun.mutate(built.body, { onSuccess: onStarted });
  };

  const noCases = dataset.case_count === 0;

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">What to evaluate</legend>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="eval-target-kind"
              checked={form.targetKind === "flow"}
              onChange={() => update({ targetKind: "flow" })}
            />
            Flow
          </label>
          <label className="flex items-center gap-2">
            <input
              type="radio"
              name="eval-target-kind"
              checked={form.targetKind === "pipeline"}
              onChange={() => update({ targetKind: "pipeline" })}
            />
            Code pipeline
          </label>
        </div>
      </fieldset>

      {form.targetKind === "flow" ? (
        <>
          <Field
            id="eval-flow"
            label="Flow"
            hint={
              flowList.length === 0
                ? "No flows yet — create one in Flows first."
                : "The first Input node receives each question; the answer is read from the output."
            }
          >
            <Select
              id="eval-flow"
              aria-describedby="eval-flow-desc"
              value={flowId}
              onChange={(e) => update({ flowId: e.target.value, flowVersion: "" })}
              disabled={flowList.length === 0}
            >
              {flowList.map((flow) => (
                <option key={flow.id} value={flow.id}>
                  {flow.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            id="eval-flow-version"
            label="Version"
            hint={
              selectedFlow && selectedFlow.latest_version === 0
                ? "This flow has no saved version yet — save a version in the builder."
                : undefined
            }
          >
            <Select
              id="eval-flow-version"
              aria-describedby="eval-flow-version-desc"
              value={form.flowVersion}
              onChange={(e) => update({ flowVersion: e.target.value })}
              disabled={!selectedFlow}
            >
              <option value="">Latest saved version</option>
              {(versions.data ?? []).map((v) => (
                <option key={v.id} value={String(v.version)}>
                  v{v.version}
                  {v.note ? ` — ${v.note}` : ""}
                </option>
              ))}
            </Select>
          </Field>
        </>
      ) : (
        <>
          <Field
            id="eval-pipeline"
            label="Pipeline"
            hint="A saved code pipeline, or a preset from the Pipeline Studio."
          >
            <Select
              id="eval-pipeline"
              aria-describedby="eval-pipeline-desc"
              value={pipelineSource}
              onChange={(e) => update({ pipelineSource: e.target.value, knowledgeBaseId: "" })}
            >
              {pipelineList.length > 0 ? (
                <optgroup label="Saved pipelines">
                  {pipelineList.map((p) => (
                    <option key={p.id} value={`saved:${p.id}`}>
                      {p.name}
                    </option>
                  ))}
                </optgroup>
              ) : null}
              <optgroup label="Presets">
                {presetList.map((p) => (
                  <option key={p.id} value={`preset:${p.id}`}>
                    {p.name}
                  </option>
                ))}
              </optgroup>
            </Select>
          </Field>
          <Field
            id="eval-kb"
            label="Knowledge base"
            hint={kbs.length === 0 ? "No knowledge bases yet — create one first." : undefined}
          >
            <Select
              id="eval-kb"
              aria-describedby="eval-kb-desc"
              value={knowledgeBaseId}
              onChange={(e) => update({ knowledgeBaseId: e.target.value })}
            >
              {pipelineHasKb ? <option value="">Pipeline’s knowledge base</option> : null}
              {!pipelineHasKb && kbs.length === 0 ? <option value="">None</option> : null}
              {kbs.map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name}
                </option>
              ))}
            </Select>
          </Field>
        </>
      )}

      <Field
        id="eval-top-k"
        label="Top k"
        hint="How many retrieved chunks count for the retrieval metrics (hit rate@k, precision@k…)."
      >
        <Input
          id="eval-top-k"
          type="number"
          min={1}
          max={MAX_TOP_K}
          aria-describedby="eval-top-k-desc"
          value={form.topK}
          onChange={(e) => update({ topK: e.target.value })}
          className="w-28"
        />
      </Field>

      <div className="flex flex-col gap-1">
        <label className="flex items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            checked={form.judge}
            aria-describedby="eval-judge-desc"
            onChange={(e) => update({ judge: e.target.checked })}
          />
          Use an LLM judge
        </label>
        <p id="eval-judge-desc" className="text-xs text-muted-foreground">
          Adds faithfulness and relevance scores rated by a model. Needs a Gemini key (your own in{" "}
          <Link to={ACCOUNT_API_KEYS_PATH} className="text-primary hover:underline">
            Account → API keys
          </Link>{" "}
          or the built-in one); without it the judge metrics show an error instead of a score.
        </p>
      </div>

      {noCases ? (
        <p className="text-sm text-warning">This dataset has no cases yet — add or import some.</p>
      ) : null}
      {validation || createRun.error ? (
        <p role="alert" className="text-sm text-danger">
          {validation ?? errorMessage(createRun.error)}
        </p>
      ) : null}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={createRun.isPending || noCases}>
          {createRun.isPending ? "Starting…" : "Start evaluation"}
        </Button>
      </div>
    </form>
  );
}
