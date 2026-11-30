/** AI builder + copilot — v0.3 contract A (see docs/v0.3-plan.md). */

import type { Flow, FlowGraph, UUID, ValidationIssue } from "@/types/api";
import type { CodePipeline, PipelineSpec } from "@/types/pipelines";

export interface AiStatus {
  provider: string;
  model: string;
  /** True when only the keyless local demo model is available (heuristic answers). */
  local_demo: boolean;
}

export interface GenerateFlowInput {
  prompt: string;
  knowledge_base_ids?: UUID[];
  name?: string;
  /** Create the flow (and v1 when valid). Default true. */
  create?: boolean;
}

export interface GenerateFlowResult {
  name: string;
  description: string;
  graph: FlowGraph;
  explanation: string;
  issues: ValidationIssue[];
  flow: Flow | null;
  provider: string;
  model: string;
  local_demo?: boolean;
}

export interface GeneratePipelineInput {
  prompt: string;
  knowledge_base_id?: UUID | null;
  save?: boolean;
}

export interface GeneratePipelineResult {
  name: string;
  description: string;
  spec: PipelineSpec;
  explanation: string;
  pipeline: CodePipeline | null;
  provider: string;
  model: string;
  local_demo?: boolean;
}

export interface GenerateCodeInput {
  prompt: string;
  spec?: PipelineSpec;
}

export interface GenerateCodeResult {
  code: string;
  explanation: string;
  language: "python";
  provider: string;
  model: string;
  local_demo?: boolean;
}

export interface CopilotMessage {
  role: "user" | "assistant";
  content: string;
}

export type CopilotProposal =
  | ProposalBase<"create_flow", { name: string; description: string; graph: FlowGraph }>
  | ProposalBase<
      "create_pipeline",
      { name: string; description: string; spec: PipelineSpec; knowledge_base_id: UUID | null }
    >
  | ProposalBase<"create_knowledge_base", { name: string; description: string }>
  | ProposalBase<"create_deployment", { flow_id: UUID; name: string }>
  /** The secret VALUE is never sent to or produced by the AI; the user types it in the card. */
  | ProposalBase<"create_secret", { name: string; description: string }>
  | ProposalBase<"navigate", { path: string; label: string }>;

interface ProposalBase<K extends string, P> {
  id: string;
  kind: K;
  title: string;
  summary: string;
  payload: P;
}

export interface CopilotResponse {
  reply: string;
  proposals: CopilotProposal[];
  provider: string;
  model: string;
  local_demo?: boolean;
}
