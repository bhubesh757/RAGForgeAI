/** Pure helpers for compare mode and answer rendering. */

import type { ContextDocument, PipelinePreset, PipelineSpec } from "@/types/pipelines";

export const BASELINE_PRESET_ID = "naive-similarity";

/** Groundedness at or above this is shown as grounded (matches the backend threshold). */
export const GROUNDED_THRESHOLD = 0.6;

/**
 * The baseline spec for compare mode: the naive preset, but with the same LLM settings and
 * prompt as the current spec so only the retrieval techniques differ.
 */
export function baselineSpec(
  presets: PipelinePreset[],
  current: PipelineSpec,
): PipelineSpec | null {
  const preset = presets.find((p) => p.id === BASELINE_PRESET_ID);
  if (!preset) return null;
  return {
    ...preset.spec,
    top_k: current.top_k,
    system_prompt: current.system_prompt,
    provider: current.provider,
    model: current.model,
    credential: current.credential,
    max_tokens: current.max_tokens,
  };
}

export interface ContextOverlap {
  shared: ContextDocument[];
  onlyA: ContextDocument[];
  onlyB: ContextDocument[];
  /** |A ∩ B| / |A ∪ B| over chunk ids (1 when both are empty). */
  jaccard: number;
}

/** Which context chunks two runs have in common. */
export function contextOverlap(a: ContextDocument[], b: ContextDocument[]): ContextOverlap {
  const idsA = new Set(a.map((d) => d.chunk_id));
  const idsB = new Set(b.map((d) => d.chunk_id));
  const shared = a.filter((d) => idsB.has(d.chunk_id));
  const onlyA = a.filter((d) => !idsB.has(d.chunk_id));
  const onlyB = b.filter((d) => !idsA.has(d.chunk_id));
  const union = new Set([...idsA, ...idsB]).size;
  return { shared, onlyA, onlyB, jaccard: union === 0 ? 1 : shared.length / union };
}

export type AnswerPart = { kind: "text"; text: string } | { kind: "cite"; label: number };

/** Split an answer into text and `[n]` citation markers. */
export function splitCitations(answer: string): AnswerPart[] {
  const parts: AnswerPart[] = [];
  const pattern = /\[(\d+)\]/g;
  let last = 0;
  for (const match of answer.matchAll(pattern)) {
    const index = match.index;
    if (index > last) parts.push({ kind: "text", text: answer.slice(last, index) });
    parts.push({ kind: "cite", label: Number(match[1]) });
    last = index + match[0].length;
  }
  if (last < answer.length) parts.push({ kind: "text", text: answer.slice(last) });
  return parts;
}

/** Badge tone for a groundedness score. */
export function groundednessTone(score: number): "success" | "warning" {
  return score >= GROUNDED_THRESHOLD ? "success" : "warning";
}
