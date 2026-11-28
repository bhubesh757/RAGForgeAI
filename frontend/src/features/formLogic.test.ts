import { describe, expect, it } from "vitest";

import { parseMetadataFilter } from "@/features/knowledge/metadataFilter";
import { uploadProblem } from "@/features/knowledge/uploadValidation";
import { INITIAL_PLAYGROUND_FORM, toPlaygroundConfig } from "@/features/playground/configForm";
import { inspectRun } from "@/features/playground/runInspection";
import { hasActiveDocuments } from "@/hooks/useKnowledgeBases";
import { formatBytes, formatCost, formatCount, formatDuration } from "@/lib/format";
import { makeDocument, makeRunDetail } from "@/test/fixtures";

const file = (name: string, size: number) => new File([new Uint8Array(size)], name);

describe("upload validation", () => {
  it("accepts supported files within the limit", () => {
    expect(uploadProblem(file("Notes.MD", 10))).toBeNull();
  });
  it("rejects unsupported types, empty files and oversize files", () => {
    expect(uploadProblem(file("run.exe", 10))).toMatch(/unsupported file type/);
    expect(uploadProblem(file("noext", 10))).toMatch(/unsupported/);
    expect(uploadProblem(file("a.txt", 0))).toMatch(/empty/);
    expect(uploadProblem(file("a.txt", 2048), 1024)).toMatch(/exceeds the 1.0 KB limit/);
  });
});

describe("metadata filter", () => {
  it("parses objects of scalar values; blank means no filter", () => {
    expect(parseMetadataFilter("  ")).toEqual({ ok: true, value: undefined });
    expect(parseMetadataFilter('{"source":"hr","year":2024,"draft":false}')).toEqual({
      ok: true,
      value: { source: "hr", year: 2024, draft: false },
    });
  });
  it("rejects invalid JSON, arrays and nested values", () => {
    expect(parseMetadataFilter("{").ok).toBe(false);
    expect(parseMetadataFilter("[1]").ok).toBe(false);
    expect(parseMetadataFilter('{"a":{"b":1}}')).toEqual({
      ok: false,
      error: 'Filter value for "a" must be a string, number or boolean.',
    });
  });
});

describe("playground config", () => {
  it("omits blank optional fields so server defaults apply", () => {
    expect(toPlaygroundConfig(INITIAL_PLAYGROUND_FORM)).toEqual({
      ok: true,
      config: { top_k: 5, score_threshold: 0, no_answer_behavior: "refuse" },
    });
  });
  it("includes provided fields and validates numbers", () => {
    const result = toPlaygroundConfig({
      ...INITIAL_PLAYGROUND_FORM,
      llmProvider: "anthropic",
      model: "m",
      temperature: "0.5",
      maxTokens: "256",
      systemPrompt: "Be brief",
      metadataFilter: '{"a":"b"}',
    });
    expect(result).toEqual({
      ok: true,
      config: {
        top_k: 5,
        score_threshold: 0,
        no_answer_behavior: "refuse",
        llm_provider: "anthropic",
        model: "m",
        temperature: 0.5,
        max_tokens: 256,
        system_prompt: "Be brief",
        metadata_filter: { a: "b" },
      },
    });
    expect(toPlaygroundConfig({ ...INITIAL_PLAYGROUND_FORM, maxTokens: "0" }).ok).toBe(false);
    expect(toPlaygroundConfig({ ...INITIAL_PLAYGROUND_FORM, temperature: "hot" }).ok).toBe(false);
  });
});

describe("run inspection", () => {
  it("extracts retrieval and prompt outputs from node runs", () => {
    const base = makeRunDetail().node_runs[0];
    const detail = makeRunDetail({
      node_runs: [
        {
          ...base,
          node_id: "retriever",
          node_type: "rag.retriever",
          outputs: { retrieval: { query: "q", top_k: 5, score_threshold: 0, chunks: [] } },
        },
        {
          ...base,
          node_id: "prompt",
          node_type: "rag.prompt_template",
          outputs: {
            prompt: {
              system: "sys",
              messages: [{ role: "user", content: "ctx" }, { bad: 1 }],
              no_context: true,
            },
          },
        },
      ],
    });
    expect(inspectRun(detail)).toEqual({
      retrieval: { query: "q", top_k: 5, score_threshold: 0, chunks: [] },
      prompt: { system: "sys", messages: [{ role: "user", content: "ctx" }], noContext: true },
    });
    expect(inspectRun(makeRunDetail())).toEqual({ retrieval: null, prompt: null });
  });
});

describe("misc helpers", () => {
  it("detects documents still being ingested", () => {
    expect(hasActiveDocuments([makeDocument({ status: "processing" })])).toBe(true);
    expect(hasActiveDocuments([makeDocument(), makeDocument({ status: "failed" })])).toBe(false);
    expect(hasActiveDocuments(undefined)).toBe(false);
  });
  it("formats unknown metrics as a dash rather than inventing numbers", () => {
    expect(formatCost(null)).toBe("—");
    expect(formatCount(undefined)).toBe("—");
    expect(formatDuration(1500)).toBe("1.50 s");
    expect(formatDuration(12.4)).toBe("12 ms");
    expect(formatBytes(1536)).toBe("1.5 KB");
  });
});
