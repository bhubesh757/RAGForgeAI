/** Code pipelines (LangGraph RAG) — v0.3 contract P (see docs/v0.3-plan.md). */

import type { CitationSource, UUID } from "@/types/api";

export type QueryStrategy = "none" | "multi_query" | "hyde" | "decompose";
export type RetrievalMode = "vector" | "keyword" | "hybrid";
export type RerankMode = "none" | "bm25" | "llm";

export interface PipelineSpec {
  query_strategy: QueryStrategy;
  num_queries: number;
  retrieval: RetrievalMode;
  candidate_k: number;
  top_k: number;
  score_threshold: number;
  rrf_k: number;
  mmr: boolean;
  mmr_lambda: number;
  rerank: RerankMode;
  grade_documents: boolean;
  max_rewrites: number;
  min_relevant: number;
  compress_context: boolean;
  self_check: boolean;
  system_prompt: string;
  provider: string | null;
  model: string | null;
  credential: string | null;
  max_tokens: number;
}

export interface PipelinePreset {
  id: string;
  name: string;
  description: string;
  techniques: string[];
  spec: PipelineSpec;
}

export interface TopologyNode {
  id: string;
  label: string;
  technique: string;
  description: string;
  kind: "terminal" | "stage";
}

export interface TopologyEdge {
  source: string;
  target: string;
  conditional: boolean;
  label: string | null;
}

export interface PipelineTopology {
  nodes: TopologyNode[];
  edges: TopologyEdge[];
  layout: Record<string, { column: number; row: number }>;
}

export interface CompileResponse {
  topology: PipelineTopology;
  code: string;
}

export interface CodePipeline {
  id: UUID;
  name: string;
  description: string;
  spec: PipelineSpec;
  knowledge_base_id: UUID | null;
  created_at: string;
  updated_at: string;
}

export interface PipelineCreateInput {
  name: string;
  description?: string;
  spec?: Partial<PipelineSpec>;
  knowledge_base_id?: UUID | null;
}

export type PipelineUpdateInput = Partial<PipelineCreateInput>;

export interface PipelineRunInput {
  question: string;
  knowledge_base_id?: UUID | null;
  spec?: PipelineSpec;
  pipeline_id?: UUID;
}

export interface ContextDocument {
  chunk_id: string;
  document_name: string;
  chunk_index: number;
  score: number;
  found_by: string[];
  excerpt: string;
  document_id?: string;
}

export interface CandidatePreview {
  chunk_id: string;
  document_name: string;
  chunk_index: number;
  score: number;
  found_by: string[];
  excerpt: string;
}

/** Free-form per-stage summary (keys depend on the stage). */
export interface StageSummary {
  queries?: string[];
  hyde_document?: string | null;
  rewrites?: number;
  relevant_count?: number;
  vector_hits?: number[];
  keyword_hits?: number[];
  count?: number;
  top?: CandidatePreview[];
  answer_chars?: number;
  citations?: number;
  groundedness?: number;
  grounded?: boolean;
  note?: string;
}

export type PipelineEvent =
  | { type: "node_started"; node: string }
  | { type: "node_finished"; node: string; duration_ms: number; summary: StageSummary }
  | { type: "node_failed"; node: string; error: string };

export interface PipelineRunResult {
  answer: string;
  citations: CitationSource[];
  documents: ContextDocument[];
  queries: string[];
  rewrites: number;
  groundedness: number | null;
  grounded: boolean | null;
  provider: string;
  model: string;
  finish_reason: string | null;
  duration_ms: number;
  trace: PipelineEvent[];
}
