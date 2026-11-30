/** Evaluation fixtures shaped like contract E (tests only). */

import type { EvalCase, EvalDataset, EvalResult, EvalRun } from "@/types/evaluation";

const NOW = "2026-12-01T10:00:00Z";

export const dataset: EvalDataset = {
  id: "ds1",
  project_id: "p1",
  name: "Handbook QA",
  description: "HR questions",
  case_count: 2,
  created_at: NOW,
  updated_at: NOW,
};

export const cases: EvalCase[] = [
  {
    id: "c1",
    dataset_id: "ds1",
    position: 0,
    question: "How many vacation days?",
    expected_answer: "25 days",
    expected_sources: ["handbook.pdf"],
    metadata: {},
  },
  {
    id: "c2",
    dataset_id: "ds1",
    position: 1,
    question: "Who approves remote work?",
    expected_answer: null,
    expected_sources: ["remote.md"],
    metadata: { topic: "remote" },
  },
];

export function makeRun(overrides: Partial<EvalRun> = {}): EvalRun {
  return {
    id: "r1",
    project_id: "p1",
    dataset_id: "ds1",
    dataset_name: "Handbook QA",
    target: { kind: "flow", flow_id: "f1", version: 2 },
    target_label: "Support bot v2",
    config: { top_k: 5, judge: true },
    evaluator_version: "v1",
    status: "succeeded",
    total: 2,
    completed: 2,
    failed: 0,
    summary: {
      metrics: {
        "hit_rate@5": { mean: 0.5, count: 2, errors: 0 },
        mrr: { mean: 0.25, count: 2, errors: 0 },
        token_f1: { mean: 0.8, count: 1, errors: 0 },
        judge_faithfulness: { mean: null, count: 0, errors: 2 },
      },
      cases_succeeded: 2,
      cases_failed: 0,
      latency_p50_ms: 420,
      latency_p95_ms: 1500,
    },
    error: null,
    rerun_of: null,
    created_at: NOW,
    started_at: NOW,
    finished_at: NOW,
    ...overrides,
  };
}

export const results: EvalResult[] = [
  {
    id: "res1",
    case_id: "c1",
    position: 0,
    question: "How many vacation days?",
    expected_answer: "25 days",
    expected_sources: ["handbook.pdf"],
    status: "succeeded",
    answer: "Employees get 25 vacation days.",
    retrieved: [
      { filename: "Handbook.pdf", chunk_index: 3, score: 0.91 },
      { filename: "benefits.md", chunk_index: 0, score: 0.5 },
    ],
    metrics: {
      "hit_rate@5": { value: 1, error: null },
      mrr: { value: 1, error: null },
      token_f1: { value: 0.8, error: null },
      judge_faithfulness: { value: null, error: "No judge model configured (add a Gemini key)" },
    },
    run_id: "run-123",
    duration_ms: 420,
    error: null,
  },
  {
    id: "res2",
    case_id: "c2",
    position: 1,
    question: "Who approves remote work?",
    expected_answer: null,
    expected_sources: ["remote.md"],
    status: "succeeded",
    answer: "Your manager.",
    retrieved: [{ filename: "benefits.md", chunk_index: 1, score: 0.4 }],
    metrics: {
      "hit_rate@5": { value: 0, error: null },
      mrr: { value: 0, error: null },
      judge_faithfulness: { value: null, error: "No judge model configured (add a Gemini key)" },
    },
    run_id: null,
    duration_ms: 1500,
    error: null,
  },
];
