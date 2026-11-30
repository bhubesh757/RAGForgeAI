/**
 * Metric labels, plain-language explanations, formatting and comparisons for
 * evaluation reports. A missing metric renders as "—" and an evaluator failure
 * as an error — never as 0.
 */

import type { EvalMetricSummary, EvalResult, EvalRun, MetricValue } from "@/types/evaluation";

/** A case passes when it ran and every scored metric is at least this value. */
export const PASS_THRESHOLD = 0.5;

const UNKNOWN = "—";

interface MetricInfo {
  label: string;
  group: "Retrieval" | "Answer" | "Groundedness" | "LLM judge";
  help: string;
}

/** Keyed by the base metric name (anything before "@k"). */
export const METRIC_INFO: Record<string, MetricInfo> = {
  hit_rate: {
    label: "Hit rate",
    group: "Retrieval",
    help: "Did any of the top-k retrieved chunks come from an expected source document? 1 = yes, 0 = no; the mean is the share of questions where the right document was found.",
  },
  precision: {
    label: "Precision",
    group: "Retrieval",
    help: "Of the distinct documents retrieved in the top k, the share that were expected. Low precision means a lot of irrelevant context.",
  },
  recall: {
    label: "Recall",
    group: "Retrieval",
    help: "Of the expected source documents, the share found in the top k. Low recall means the answer may be missing information.",
  },
  mrr: {
    label: "MRR",
    group: "Retrieval",
    help: "Mean reciprocal rank: 1 when the first expected document is ranked first, 0.5 when second, 0.33 when third, and 0 when it is not retrieved. Rewards putting the right document at the top.",
  },
  exact_match: {
    label: "Exact match",
    group: "Answer",
    help: "1 when the answer equals the expected answer after ignoring case, punctuation, articles and extra spaces; otherwise 0. Strict — best for short factual answers.",
  },
  contains_answer: {
    label: "Contains answer",
    group: "Answer",
    help: "1 when the expected answer appears inside the generated answer (after the same normalisation); otherwise 0.",
  },
  token_f1: {
    label: "Token F1",
    group: "Answer",
    help: "Word overlap between the answer and the expected answer (balances words that match against extra or missing words). 1 = same words, 0 = nothing in common.",
  },
  groundedness: {
    label: "Groundedness",
    group: "Groundedness",
    help: "Share of answer sentences supported by the retrieved context (word overlap). Low groundedness suggests the model added facts not in the documents.",
  },
  judge_faithfulness: {
    label: "Judge: faithfulness",
    group: "LLM judge",
    help: "An LLM rates (1–5, scaled to 0–1) whether the answer only states what the retrieved context supports.",
  },
  judge_relevance: {
    label: "Judge: relevance",
    group: "LLM judge",
    help: "An LLM rates (1–5, scaled to 0–1) how directly the answer addresses the question.",
  },
};

const METRIC_ORDER = Object.keys(METRIC_INFO);

function baseName(name: string): string {
  return name.split("@")[0];
}

/** Display label: "hit_rate@5" → "Hit rate@5"; unknown names are shown as-is. */
export function metricLabel(name: string): string {
  const info = METRIC_INFO[baseName(name)];
  if (!info) return name;
  const suffix = name.includes("@") ? name.slice(name.indexOf("@")) : "";
  return `${info.label}${suffix}`;
}

export function metricHelp(name: string): string | null {
  return METRIC_INFO[baseName(name)]?.help ?? null;
}

/** Sort metric names in the guide's order; unknown metrics last, alphabetically. */
export function sortMetricNames(names: Iterable<string>): string[] {
  const rank = (name: string) => {
    const index = METRIC_ORDER.indexOf(baseName(name));
    return index === -1 ? METRIC_ORDER.length : index;
  };
  return [...new Set(names)].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
}

/** Score in [0,1] with two decimals; null/undefined → "—". */
export function formatScoreValue(value: number | null | undefined): string {
  return value === null || value === undefined || Number.isNaN(value) ? UNKNOWN : value.toFixed(2);
}

export type MetricDisplay =
  | { kind: "missing"; text: string }
  | { kind: "error"; text: string; message: string }
  | { kind: "value"; text: string; value: number };

/** How one per-case metric renders: value, error (with message) or not measured. */
export function describeMetric(metric: MetricValue | undefined): MetricDisplay {
  if (!metric) return { kind: "missing", text: UNKNOWN };
  if (metric.error) return { kind: "error", text: "error", message: metric.error };
  if (metric.value === null || Number.isNaN(metric.value)) {
    return { kind: "missing", text: UNKNOWN };
  }
  return { kind: "value", text: formatScoreValue(metric.value), value: metric.value };
}

/** How an aggregate metric renders: the mean, or an error state when every case errored. */
export function describeSummaryMetric(summary: EvalMetricSummary | undefined): MetricDisplay {
  if (!summary) return { kind: "missing", text: UNKNOWN };
  if (summary.mean === null) {
    return summary.errors > 0
      ? {
          kind: "error",
          text: "error",
          message: `All ${summary.errors} measurement${summary.errors === 1 ? "" : "s"} failed`,
        }
      : { kind: "missing", text: UNKNOWN };
  }
  return { kind: "value", text: formatScoreValue(summary.mean), value: summary.mean };
}

export type CaseVerdict = "pass" | "fail" | "error";

/**
 * Pass/fail for one case: "error" when it did not run, "fail" when any scored
 * metric is below `PASS_THRESHOLD`, otherwise "pass". Metric errors don't count
 * as a score (they are shown separately).
 */
export function caseVerdict(result: EvalResult): CaseVerdict {
  if (result.status === "failed") return "error";
  const values = Object.values(result.metrics);
  if (values.some((m) => m.error === null && m.value !== null && m.value < PASS_THRESHOLD)) {
    return "fail";
  }
  return "pass";
}

/** Sources matched case-insensitively on the filename. */
export function sourceMatches(filename: string, expected: string[]): boolean {
  const lower = filename.toLowerCase();
  return expected.some((e) => e.toLowerCase() === lower);
}

/** Expected sources with whether each one was retrieved. */
export function expectedSourceHits(result: EvalResult): { filename: string; found: boolean }[] {
  const retrieved = new Set(result.retrieved.map((r) => r.filename.toLowerCase()));
  return result.expected_sources.map((filename) => ({
    filename,
    found: retrieved.has(filename.toLowerCase()),
  }));
}

export interface MetricDelta {
  name: string;
  baseline: number | null;
  candidate: number | null;
  /** candidate − baseline, or null when either side is missing. */
  delta: number | null;
}

/** Per-metric mean deltas between two runs (union of metric names). */
export function compareRuns(baseline: EvalRun, candidate: EvalRun): MetricDelta[] {
  const a = baseline.summary?.metrics ?? {};
  const b = candidate.summary?.metrics ?? {};
  return sortMetricNames([...Object.keys(a), ...Object.keys(b)]).map((name) => {
    const left = a[name]?.mean ?? null;
    const right = b[name]?.mean ?? null;
    return {
      name,
      baseline: left,
      candidate: right,
      delta: left === null || right === null ? null : right - left,
    };
  });
}

/** Signed delta text, e.g. "+0.12", "−0.05", "0.00"; null → "—". */
export function formatDelta(delta: number | null, digits = 2): string {
  if (delta === null) return UNKNOWN;
  const rounded = Number(delta.toFixed(digits));
  if (rounded === 0) return (0).toFixed(digits);
  return `${rounded > 0 ? "+" : "−"}${Math.abs(rounded).toFixed(digits)}`;
}

/** Tone of a delta: for scores higher is better; for latency lower is better. */
export function deltaTone(
  delta: number | null,
  higherIsBetter = true,
): "better" | "worse" | "same" | "unknown" {
  if (delta === null) return "unknown";
  if (Math.abs(delta) < 0.005) return "same";
  return delta > 0 === higherIsBetter ? "better" : "worse";
}

/** Progress percent for a run (0–100). */
export function runProgress(run: Pick<EvalRun, "total" | "completed">): number {
  if (run.total <= 0) return 0;
  return Math.min(100, Math.round((run.completed / run.total) * 100));
}
