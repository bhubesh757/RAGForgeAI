/** Evaluation studio — v0.4 contract E (see docs/v0.4-plan.md). */

import type { ISODateTime, UUID } from "@/types/api";
import type { PipelineSpec } from "@/types/pipelines";

export interface EvalDataset {
  id: UUID;
  project_id: UUID;
  name: string;
  description: string;
  case_count: number;
  created_at: ISODateTime;
  updated_at: ISODateTime;
}

export interface EvalDatasetInput {
  name: string;
  description?: string;
}

export interface EvalCase {
  id: UUID;
  dataset_id: UUID;
  position: number;
  question: string;
  expected_answer: string | null;
  /** Document filenames; matching is case-insensitive. */
  expected_sources: string[];
  metadata: Record<string, unknown>;
}

/** One case as sent to create/import endpoints and returned by export. */
export interface EvalCaseInput {
  question: string;
  expected_answer?: string | null;
  expected_sources?: string[];
  metadata?: Record<string, unknown>;
}

export interface EvalImportInput {
  cases: EvalCaseInput[];
  replace?: boolean;
}

export interface EvalImportResult {
  imported: number;
}

export interface EvalDatasetExport {
  name: string;
  description: string;
  cases: EvalCaseInput[];
}

export interface FlowEvalTarget {
  kind: "flow";
  flow_id: UUID;
  /** Latest saved version when omitted. */
  version?: number;
}

export interface PipelineEvalTarget {
  kind: "pipeline";
  pipeline_id?: UUID;
  spec?: PipelineSpec;
  knowledge_base_id?: UUID;
}

export type EvalTarget = FlowEvalTarget | PipelineEvalTarget;

export interface EvalRunConfig {
  top_k: number;
  judge: boolean;
}

export interface EvalRunCreateInput {
  dataset_id: UUID;
  target: EvalTarget;
  config?: Partial<EvalRunConfig>;
}

export type EvalRunStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";

export interface ApiErrorInfo {
  code: string;
  message: string;
}

export interface EvalMetricSummary {
  mean: number | null;
  count: number;
  errors: number;
}

export interface EvalSummary {
  metrics: Record<string, EvalMetricSummary>;
  cases_succeeded: number;
  cases_failed: number;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
}

export interface EvalRun {
  id: UUID;
  project_id: UUID;
  dataset_id: UUID;
  dataset_name: string;
  target: EvalTarget;
  target_label: string;
  config: EvalRunConfig;
  evaluator_version: string;
  status: EvalRunStatus;
  total: number;
  completed: number;
  failed: number;
  summary: EvalSummary | null;
  error: ApiErrorInfo | null;
  rerun_of: UUID | null;
  created_at: ISODateTime;
  started_at: ISODateTime | null;
  finished_at: ISODateTime | null;
}

/** A metric is only present when the case has the data for it; failures carry `error`, never 0. */
export interface MetricValue {
  value: number | null;
  error: string | null;
}

export interface RetrievedChunk {
  filename: string;
  chunk_index: number;
  score: number;
}

export interface EvalResult {
  id: UUID;
  case_id: UUID;
  position: number;
  question: string;
  expected_answer: string | null;
  expected_sources: string[];
  status: "succeeded" | "failed";
  answer: string | null;
  retrieved: RetrievedChunk[];
  metrics: Record<string, MetricValue>;
  run_id: UUID | null;
  duration_ms: number | null;
  error: ApiErrorInfo | null;
}
