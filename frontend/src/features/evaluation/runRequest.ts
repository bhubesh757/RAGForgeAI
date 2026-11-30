/** Build the `POST /eval-runs` body from the "Run evaluation" dialog state. */

import { DEFAULT_TOP_K, MAX_TOP_K } from "@/config/constants";
import type { CodePipeline, PipelinePreset } from "@/types/pipelines";
import type { EvalRunCreateInput } from "@/types/evaluation";

export interface RunFormState {
  targetKind: "flow" | "pipeline";
  flowId: string;
  /** "" = latest saved version. */
  flowVersion: string;
  /** "saved:<id>" or "preset:<id>". */
  pipelineSource: string;
  /** "" = use the saved pipeline's knowledge base. */
  knowledgeBaseId: string;
  topK: string;
  judge: boolean;
}

export const initialRunForm: RunFormState = {
  targetKind: "flow",
  flowId: "",
  flowVersion: "",
  pipelineSource: "",
  knowledgeBaseId: "",
  topK: String(DEFAULT_TOP_K),
  judge: false,
};

export type BuildResult = { ok: true; body: EvalRunCreateInput } | { ok: false; error: string };

export function buildEvalRunRequest(
  datasetId: string,
  form: RunFormState,
  options: { pipelines: CodePipeline[]; presets: PipelinePreset[] },
): BuildResult {
  const topK = Number(form.topK);
  if (!Number.isInteger(topK) || topK < 1 || topK > MAX_TOP_K) {
    return { ok: false, error: `Top k must be a whole number between 1 and ${MAX_TOP_K}.` };
  }
  const config = { top_k: topK, judge: form.judge };

  if (form.targetKind === "flow") {
    if (!form.flowId) return { ok: false, error: "Choose a flow to evaluate." };
    const target: EvalRunCreateInput["target"] = { kind: "flow", flow_id: form.flowId };
    if (form.flowVersion !== "") target.version = Number(form.flowVersion);
    return { ok: true, body: { dataset_id: datasetId, target, config } };
  }

  const [sourceKind, sourceId] = form.pipelineSource.split(":", 2);
  if (sourceKind === "saved") {
    const pipeline = options.pipelines.find((p) => p.id === sourceId);
    if (!pipeline) return { ok: false, error: "Choose a pipeline to evaluate." };
    const kbId = form.knowledgeBaseId || pipeline.knowledge_base_id;
    if (!kbId) {
      return { ok: false, error: "This pipeline has no knowledge base — choose one." };
    }
    return {
      ok: true,
      body: {
        dataset_id: datasetId,
        target: {
          kind: "pipeline",
          pipeline_id: pipeline.id,
          ...(form.knowledgeBaseId ? { knowledge_base_id: form.knowledgeBaseId } : {}),
        },
        config,
      },
    };
  }
  if (sourceKind === "preset") {
    const preset = options.presets.find((p) => p.id === sourceId);
    if (!preset) return { ok: false, error: "Choose a pipeline to evaluate." };
    if (!form.knowledgeBaseId) return { ok: false, error: "Choose a knowledge base." };
    return {
      ok: true,
      body: {
        dataset_id: datasetId,
        target: { kind: "pipeline", spec: preset.spec, knowledge_base_id: form.knowledgeBaseId },
        config,
      },
    };
  }
  return { ok: false, error: "Choose a pipeline to evaluate." };
}
