import { describe, expect, it } from "vitest";

import {
  canImport,
  detectFormat,
  MAX_IMPORT_CASES,
  parseCsv,
  parseImportFile,
  parseSourcesField,
} from "@/features/evaluation/importParse";
import {
  caseVerdict,
  compareRuns,
  deltaTone,
  describeMetric,
  describeSummaryMetric,
  expectedSourceHits,
  formatDelta,
  formatScoreValue,
  metricLabel,
  runProgress,
  sortMetricNames,
} from "@/features/evaluation/metrics";
import { buildEvalRunRequest, initialRunForm } from "@/features/evaluation/runRequest";
import { makeRun, results } from "@/features/evaluation/testFixtures";
import { evalRunRefetchInterval, EVAL_POLL_INTERVAL_MS } from "@/hooks/useEvaluations";
import { presets } from "@/features/pipelines/testFixtures";
import type { CodePipeline } from "@/types/pipelines";

describe("import parsing", () => {
  it("parses a JSON array and the exported {cases} object", () => {
    const array = parseImportFile(
      "cases.json",
      JSON.stringify([
        { question: " Q1 ", expected_answer: "A1", expected_sources: ["a.pdf", " b.md "] },
        { question: "Q2", expected_sources: "c.pdf; d.pdf", metadata: { tag: "x" } },
      ]),
    );
    expect(array.format).toBe("json");
    expect(array.errors).toEqual([]);
    expect(array.cases).toEqual([
      { question: "Q1", expected_answer: "A1", expected_sources: ["a.pdf", "b.md"], metadata: {} },
      {
        question: "Q2",
        expected_answer: null,
        expected_sources: ["c.pdf", "d.pdf"],
        metadata: { tag: "x" },
      },
    ]);

    const exported = parseImportFile(
      "export.json",
      JSON.stringify({ name: "x", description: "", cases: [{ question: "Q" }] }),
    );
    expect(exported.cases).toHaveLength(1);
    expect(canImport(exported)).toBe(true);
  });

  it("reports bad JSON rows and keeps the valid ones", () => {
    const parsed = parseImportFile(
      "cases.json",
      JSON.stringify([
        { question: "ok" },
        { question: "" },
        "nope",
        { question: "x", expected_sources: [1, 2] },
        { question: "y", metadata: [1] },
        { question: "z".repeat(4001) },
      ]),
    );
    expect(parsed.cases.map((c) => c.question)).toEqual(["ok"]);
    expect(parsed.errors).toEqual([
      "Case 2: question is required.",
      "Case 3: expected an object.",
      "Case 4: expected_sources must be a list of filenames.",
      "Case 5: metadata must be an object.",
      "Case 6: question is longer than 4000 characters.",
    ]);
  });

  it("rejects invalid JSON and wrong top-level shapes", () => {
    expect(parseImportFile("a.json", "{oops").errors).toEqual(["The file is not valid JSON."]);
    expect(parseImportFile("a.json", '{"foo": 1}').errors[0]).toMatch(/JSON array of cases/);
    expect(canImport(parseImportFile("a.json", "[]"))).toBe(false);
    expect(parseImportFile("a.json", "[]").errors).toEqual(["The file contains no cases."]);
  });

  it("parses JSONL line by line, skipping blank lines and reporting bad ones", () => {
    const text =
      '{"question": "Q1"}\n\n{bad json}\n{"expected_answer": "A"}\r\n{"question": "Q4"}\n';
    const parsed = parseImportFile("cases.jsonl", text);
    expect(parsed.format).toBe("jsonl");
    expect(parsed.cases.map((c) => c.question)).toEqual(["Q1", "Q4"]);
    expect(parsed.errors).toEqual(["Line 3: not valid JSON.", "Line 4: question is required."]);
  });

  it("parses CSV with quotes, embedded commas/newlines, sources and extra columns", () => {
    const text = [
      "﻿question,expected_answer,expected_sources,metadata,topic",
      '"How many days, total?","25 ""vacation"" days","a.pdf;b.md",,leave',
      '"Multi\nline",,,"{""k"": 1}",',
      ",missing question,,,",
      'Bad meta,,,"{not json}",',
    ].join("\r\n");
    const parsed = parseImportFile("cases.csv", text);
    expect(parsed.format).toBe("csv");
    expect(parsed.cases).toEqual([
      {
        question: "How many days, total?",
        expected_answer: '25 "vacation" days',
        expected_sources: ["a.pdf", "b.md"],
        metadata: { topic: "leave" },
      },
      { question: "Multi\nline", expected_answer: null, expected_sources: [], metadata: { k: 1 } },
    ]);
    expect(parsed.errors).toEqual([
      "Row 3: question is required.",
      "Row 4: metadata must be an object.",
    ]);
  });

  it("requires a question column in CSV", () => {
    expect(parseImportFile("a.csv", "prompt,answer\nhi,there").errors).toEqual([
      'The CSV needs a header row with a "question" column.',
    ]);
  });

  it("caps imports at the server limit", () => {
    const many = Array.from({ length: MAX_IMPORT_CASES + 1 }, (_, i) => ({ question: `Q${i}` }));
    const parsed = parseImportFile("many.json", JSON.stringify(many));
    expect(canImport(parsed)).toBe(false);
    expect(parsed.errors.at(-1)).toMatch(/Only 500 cases/);
  });

  it("detects the format from the extension or the content", () => {
    expect(detectFormat("x.ndjson", "")).toBe("jsonl");
    expect(detectFormat("x.txt", "[]")).toBe("json");
    expect(detectFormat("x.txt", '{"question": "a"}\n{"question": "b"}')).toBe("jsonl");
    expect(detectFormat("x.txt", '{"cases": []}')).toBe("json");
    expect(detectFormat("x.txt", "question\nq")).toBe("csv");
    expect(parseCsv('a,"b\n"\n\n1,2')).toEqual([
      ["a", "b\n"],
      ["1", "2"],
    ]);
    expect(parseSourcesField("a.pdf, b.md;c.txt\n")).toEqual(["a.pdf", "b.md", "c.txt"]);
  });
});

describe("metric formatting", () => {
  it("renders values, errors and missing metrics distinctly — never 0 for missing", () => {
    expect(describeMetric({ value: 0.756, error: null })).toEqual({
      kind: "value",
      text: "0.76",
      value: 0.756,
    });
    expect(describeMetric({ value: 0, error: null }).text).toBe("0.00");
    expect(describeMetric({ value: null, error: "judge failed" })).toEqual({
      kind: "error",
      text: "error",
      message: "judge failed",
    });
    expect(describeMetric(undefined)).toEqual({ kind: "missing", text: "—" });
    expect(describeMetric({ value: null, error: null })).toEqual({ kind: "missing", text: "—" });
    expect(formatScoreValue(null)).toBe("—");
  });

  it("aggregates: mean, all-errors and no data", () => {
    expect(describeSummaryMetric({ mean: 0.5, count: 2, errors: 1 }).text).toBe("0.50");
    expect(describeSummaryMetric({ mean: null, count: 0, errors: 3 })).toEqual({
      kind: "error",
      text: "error",
      message: "All 3 measurements failed",
    });
    expect(describeSummaryMetric({ mean: null, count: 0, errors: 0 }).kind).toBe("missing");
  });

  it("labels and orders metrics", () => {
    expect(metricLabel("hit_rate@5")).toBe("Hit rate@5");
    expect(metricLabel("mrr")).toBe("MRR");
    expect(metricLabel("custom_metric")).toBe("custom_metric");
    expect(sortMetricNames(["zzz", "groundedness", "mrr", "hit_rate@3", "mrr"])).toEqual([
      "hit_rate@3",
      "mrr",
      "groundedness",
      "zzz",
    ]);
  });

  it("derives case verdicts and source hits", () => {
    expect(caseVerdict(results[0])).toBe("pass");
    expect(caseVerdict(results[1])).toBe("fail");
    expect(caseVerdict({ ...results[0], status: "failed" })).toBe("error");
    expect(expectedSourceHits(results[0])).toEqual([{ filename: "handbook.pdf", found: true }]);
    expect(expectedSourceHits(results[1])).toEqual([{ filename: "remote.md", found: false }]);
  });

  it("compares runs with signed deltas", () => {
    const baseline = makeRun({ id: "a" });
    const candidate = makeRun({
      id: "b",
      summary: {
        ...baseline.summary!,
        metrics: {
          "hit_rate@5": { mean: 0.75, count: 2, errors: 0 },
          mrr: { mean: 0.25, count: 2, errors: 0 },
          groundedness: { mean: 0.9, count: 2, errors: 0 },
        },
      },
    });
    const deltas = compareRuns(baseline, candidate);
    expect(deltas.map((d) => [d.name, d.delta])).toEqual([
      ["hit_rate@5", 0.25],
      ["mrr", 0],
      ["token_f1", null],
      ["groundedness", null],
      ["judge_faithfulness", null],
    ]);
    expect(formatDelta(0.25)).toBe("+0.25");
    expect(formatDelta(-0.051)).toBe("−0.05");
    expect(formatDelta(0.0001)).toBe("0.00");
    expect(formatDelta(null)).toBe("—");
    expect(deltaTone(0.25)).toBe("better");
    expect(deltaTone(-0.25)).toBe("worse");
    expect(deltaTone(100, false)).toBe("worse");
    expect(deltaTone(null)).toBe("unknown");
    expect(runProgress({ total: 4, completed: 1 })).toBe(25);
    expect(runProgress({ total: 0, completed: 0 })).toBe(0);
  });
});

describe("polling interval", () => {
  it("polls while queued/running and stops on terminal status", () => {
    expect(evalRunRefetchInterval(makeRun({ status: "queued" }))).toBe(EVAL_POLL_INTERVAL_MS);
    expect(evalRunRefetchInterval(makeRun({ status: "running" }))).toBe(EVAL_POLL_INTERVAL_MS);
    for (const status of ["succeeded", "failed", "cancelled"] as const) {
      expect(evalRunRefetchInterval(makeRun({ status }))).toBe(false);
    }
    expect(evalRunRefetchInterval(undefined)).toBe(false);
  });
});

describe("run request body", () => {
  const pipelines: CodePipeline[] = [
    {
      id: "pl1",
      name: "Saved",
      description: "",
      spec: presets[0].spec,
      knowledge_base_id: "kb1",
      created_at: "",
      updated_at: "",
    },
    {
      id: "pl2",
      name: "No KB",
      description: "",
      spec: presets[0].spec,
      knowledge_base_id: null,
      created_at: "",
      updated_at: "",
    },
  ];
  const options = { pipelines, presets };

  it("builds a flow target (latest version omitted, pinned version as int)", () => {
    expect(buildEvalRunRequest("ds1", { ...initialRunForm, flowId: "f1" }, options)).toEqual({
      ok: true,
      body: {
        dataset_id: "ds1",
        target: { kind: "flow", flow_id: "f1" },
        config: { top_k: 5, judge: false },
      },
    });
    const pinned = buildEvalRunRequest(
      "ds1",
      { ...initialRunForm, flowId: "f1", flowVersion: "3", topK: "8", judge: true },
      options,
    );
    expect(pinned).toEqual({
      ok: true,
      body: {
        dataset_id: "ds1",
        target: { kind: "flow", flow_id: "f1", version: 3 },
        config: { top_k: 8, judge: true },
      },
    });
  });

  it("builds pipeline targets from saved pipelines and presets", () => {
    const base = { ...initialRunForm, targetKind: "pipeline" as const };
    expect(
      buildEvalRunRequest("ds1", { ...base, pipelineSource: "saved:pl1" }, options),
    ).toMatchObject({
      ok: true,
      body: { target: { kind: "pipeline", pipeline_id: "pl1" } },
    });
    const saved = buildEvalRunRequest("ds1", { ...base, pipelineSource: "saved:pl1" }, options);
    expect(saved.ok && "knowledge_base_id" in saved.body.target).toBe(false);
    expect(buildEvalRunRequest("ds1", { ...base, pipelineSource: "saved:pl2" }, options)).toEqual({
      ok: false,
      error: "This pipeline has no knowledge base — choose one.",
    });
    expect(
      buildEvalRunRequest(
        "ds1",
        { ...base, pipelineSource: "saved:pl2", knowledgeBaseId: "kb2" },
        options,
      ),
    ).toMatchObject({
      ok: true,
      body: { target: { pipeline_id: "pl2", knowledge_base_id: "kb2" } },
    });
    expect(
      buildEvalRunRequest(
        "ds1",
        { ...base, pipelineSource: `preset:${presets[1].id}`, knowledgeBaseId: "kb1" },
        options,
      ),
    ).toEqual({
      ok: true,
      body: {
        dataset_id: "ds1",
        target: { kind: "pipeline", spec: presets[1].spec, knowledge_base_id: "kb1" },
        config: { top_k: 5, judge: false },
      },
    });
    expect(
      buildEvalRunRequest("ds1", { ...base, pipelineSource: `preset:${presets[1].id}` }, options),
    ).toEqual({ ok: false, error: "Choose a knowledge base." });
  });

  it("validates flow choice and top k", () => {
    expect(buildEvalRunRequest("ds1", initialRunForm, options)).toEqual({
      ok: false,
      error: "Choose a flow to evaluate.",
    });
    for (const topK of ["0", "51", "2.5", ""]) {
      const result = buildEvalRunRequest("ds1", { ...initialRunForm, flowId: "f1", topK }, options);
      expect(result.ok).toBe(false);
    }
  });
});
