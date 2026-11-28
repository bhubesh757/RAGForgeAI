/**
 * Extracts retrieval results and the rendered prompt from a playground run's
 * node traces (the built-in graph uses `rag.retriever` and `rag.prompt_template`).
 */

import type { PromptMessage, RetrievalResult, RunDetail } from "@/types/api";

const RETRIEVER_NODE_TYPE = "rag.retriever";
const PROMPT_NODE_TYPE = "rag.prompt_template";
const RETRIEVAL_OUTPUT_PORT = "retrieval";
const PROMPT_OUTPUT_PORT = "prompt";

export interface PromptInspection {
  system: string;
  messages: PromptMessage[];
  noContext: boolean;
}

export interface RunInspection {
  retrieval: RetrievalResult | null;
  prompt: PromptInspection | null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asRetrieval(value: unknown): RetrievalResult | null {
  if (!isRecord(value) || !Array.isArray(value.chunks) || typeof value.query !== "string")
    return null;
  return value as unknown as RetrievalResult;
}

function asPrompt(value: unknown): PromptInspection | null {
  if (!isRecord(value) || typeof value.system !== "string" || !Array.isArray(value.messages))
    return null;
  const messages = value.messages.filter(
    (m): m is PromptMessage =>
      isRecord(m) && typeof m.role === "string" && typeof m.content === "string",
  );
  return { system: value.system, messages, noContext: value.no_context === true };
}

/** Pull the retrieval and prompt outputs out of a run detail, when present. */
export function inspectRun(detail: RunDetail): RunInspection {
  const retriever = detail.node_runs.find((n) => n.node_type === RETRIEVER_NODE_TYPE);
  const prompt = detail.node_runs.find((n) => n.node_type === PROMPT_NODE_TYPE);
  return {
    retrieval: asRetrieval(retriever?.outputs?.[RETRIEVAL_OUTPUT_PORT]),
    prompt: asPrompt(prompt?.outputs?.[PROMPT_OUTPUT_PORT]),
  };
}
