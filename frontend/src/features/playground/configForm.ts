/** Playground configuration form state and its conversion to the API's `PlaygroundConfig`. */

import { DEFAULT_SCORE_THRESHOLD, DEFAULT_TOP_K } from "@/config/constants";
import { parseMetadataFilter } from "@/features/knowledge/metadataFilter";
import type { NoAnswerBehavior, PlaygroundConfig } from "@/types/api";

/** Raw form values (strings for optional fields so "empty" means "server default"). */
export interface PlaygroundFormState {
  knowledgeBaseId: string;
  topK: number;
  scoreThreshold: number;
  metadataFilter: string;
  systemPrompt: string;
  promptTemplate: string;
  llmProvider: string;
  model: string;
  /** Secret name holding the provider key; "" = automatic (conventional secret or server key). */
  credential: string;
  temperature: string;
  maxTokens: string;
  noAnswerBehavior: NoAnswerBehavior;
}

export const INITIAL_PLAYGROUND_FORM: PlaygroundFormState = {
  knowledgeBaseId: "",
  topK: DEFAULT_TOP_K,
  scoreThreshold: DEFAULT_SCORE_THRESHOLD,
  metadataFilter: "",
  systemPrompt: "",
  promptTemplate: "",
  llmProvider: "",
  model: "",
  credential: "",
  temperature: "",
  maxTokens: "",
  noAnswerBehavior: "refuse",
};

export type PlaygroundConfigResult =
  { ok: true; config: PlaygroundConfig } | { ok: false; error: string };

/** Build the request config, omitting blank optional fields so server defaults apply. */
export function toPlaygroundConfig(form: PlaygroundFormState): PlaygroundConfigResult {
  const filter = parseMetadataFilter(form.metadataFilter);
  if (!filter.ok) return { ok: false, error: filter.error };
  const config: PlaygroundConfig = {
    top_k: form.topK,
    score_threshold: form.scoreThreshold,
    no_answer_behavior: form.noAnswerBehavior,
  };
  if (filter.value) config.metadata_filter = filter.value;
  if (form.systemPrompt.trim()) config.system_prompt = form.systemPrompt;
  if (form.promptTemplate.trim()) config.prompt_template = form.promptTemplate;
  if (form.llmProvider) config.llm_provider = form.llmProvider;
  if (form.model) config.model = form.model;
  if (form.credential) config.credential = form.credential;
  if (form.temperature.trim() !== "") {
    const temperature = Number(form.temperature);
    if (Number.isNaN(temperature)) return { ok: false, error: "Temperature must be a number." };
    config.temperature = temperature;
  }
  if (form.maxTokens.trim() !== "") {
    const maxTokens = Number(form.maxTokens);
    if (!Number.isInteger(maxTokens) || maxTokens < 1)
      return { ok: false, error: "Max tokens must be a positive whole number." };
    config.max_tokens = maxTokens;
  }
  return { ok: true, config };
}
