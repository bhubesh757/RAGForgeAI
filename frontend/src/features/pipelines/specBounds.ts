/** Numeric `PipelineSpec` bounds (mirror the backend validation). */

import type { PipelineSpec } from "@/types/pipelines";

export type NumericKey = {
  [K in keyof PipelineSpec]: PipelineSpec[K] extends number ? K : never;
}[keyof PipelineSpec];

/** Bounds mirror the backend `PipelineSpec` validation. */
export const NUMBER_BOUNDS: Record<NumericKey, { min: number; max: number; step: number }> = {
  num_queries: { min: 2, max: 5, step: 1 },
  candidate_k: { min: 1, max: 100, step: 1 },
  top_k: { min: 1, max: 20, step: 1 },
  score_threshold: { min: -1, max: 1, step: 0.05 },
  rrf_k: { min: 1, max: 1000, step: 1 },
  mmr_lambda: { min: 0, max: 1, step: 0.05 },
  max_rewrites: { min: 0, max: 3, step: 1 },
  min_relevant: { min: 1, max: 10, step: 1 },
  max_tokens: { min: 64, max: 8192, step: 64 },
};

/** Clamp a numeric field into its valid range (NaN → minimum). */
export function clampSpecNumber(key: NumericKey, value: number): number {
  const { min, max } = NUMBER_BOUNDS[key];
  if (Number.isNaN(value)) return min;
  return Math.min(max, Math.max(min, value));
}
