/** Test fixtures shaped exactly like the backend contracts (tests only). */

import type {
  KbDocument,
  KnowledgeBase,
  NodeDefinition,
  PlaygroundMessage,
  Project,
  RunDetail,
  RunEvent,
  User,
} from "@/types/api";

const NOW = "2026-11-28T12:00:00Z";

export const user: User = {
  id: "u1",
  email: "ada@example.com",
  display_name: "Ada",
  organization_id: "o1",
  created_at: NOW,
};

export const project: Project = {
  id: "p1",
  name: "Handbook QA",
  description: "HR docs",
  created_at: NOW,
  updated_at: NOW,
};

export const knowledgeBase: KnowledgeBase = {
  id: "kb1",
  project_id: "p1",
  name: "Handbook",
  description: "",
  embedding_provider: "local-hash",
  embedding_model: "local-hash-v1",
  embedding_dimension: 384,
  chunk_size: 1000,
  chunk_overlap: 150,
  document_count: 1,
  chunk_count: 3,
  created_at: NOW,
  updated_at: NOW,
};

export function makeDocument(overrides: Partial<KbDocument> = {}): KbDocument {
  return {
    id: "d1",
    knowledge_base_id: "kb1",
    filename: "handbook.pdf",
    content_type: "application/pdf",
    size_bytes: 2048,
    status: "indexed",
    error_message: null,
    metadata: {},
    chunk_count: 3,
    created_at: NOW,
    updated_at: NOW,
    indexed_at: NOW,
    ...overrides,
  };
}

const port = (name: string, type: NodeDefinition["inputs"][number]["type"], required = true) => ({
  name,
  type,
  label: name.charAt(0).toUpperCase() + name.slice(1).replace("_", " "),
  required,
  description: "",
});

export const nodeDefinitions: NodeDefinition[] = [
  {
    type: "core.input",
    version: 1,
    display_name: "Input",
    category: "input_output",
    description: "Text provided when the run starts.",
    inputs: [],
    outputs: [port("text", "text")],
    config_schema: {
      type: "object",
      properties: {
        name: { type: "string", title: "Name", minLength: 1 },
        default_value: {
          anyOf: [{ type: "string" }, { type: "null" }],
          default: null,
          title: "Default Value",
        },
      },
      required: ["name"],
    },
    timeout_seconds: null,
    max_retries: 0,
    secret_config_fields: [],
    ui: {},
  },
  {
    type: "core.output",
    version: 1,
    display_name: "Output",
    category: "input_output",
    description: "Exposes a value as a run output.",
    inputs: [port("value", "any")],
    outputs: [],
    config_schema: {
      type: "object",
      properties: { name: { type: "string", title: "Name", default: "output" } },
    },
    timeout_seconds: null,
    max_retries: 0,
    secret_config_fields: [],
    ui: {},
  },
  {
    type: "rag.retriever",
    version: 1,
    display_name: "Retriever",
    category: "retrieval",
    description: "Vector search over a knowledge base.",
    inputs: [port("query", "text"), port("knowledge_base", "knowledge_base")],
    outputs: [port("retrieval", "retrieval")],
    config_schema: {
      type: "object",
      properties: {
        top_k: { type: "integer", title: "Top K", default: 5, minimum: 1, maximum: 50 },
        score_threshold: { type: "number", title: "Score Threshold", default: 0 },
      },
    },
    timeout_seconds: null,
    max_retries: 0,
    secret_config_fields: [],
    ui: {},
  },
];

export function makeRunDetail(overrides: Partial<RunDetail> = {}): RunDetail {
  return {
    id: "r1",
    project_id: "p1",
    flow_id: "f1",
    flow_version: null,
    source: "flow",
    status: "succeeded",
    inputs: { input_1: "hello" },
    outputs: { output_1: "HELLO" },
    error: null,
    metrics: {
      duration_ms: 42,
      prompt_tokens: null,
      completion_tokens: null,
      total_tokens: null,
      cost_usd: null,
    },
    created_at: NOW,
    started_at: NOW,
    finished_at: NOW,
    node_runs: [
      {
        node_id: "input_1",
        node_type: "core.input",
        status: "succeeded",
        inputs: {},
        outputs: { text: "hello" },
        error: null,
        metrics: {},
        logs: [{ ts: NOW, level: "info", message: "read input" }],
        attempts: 1,
        duration_ms: 3,
        started_at: NOW,
        finished_at: NOW,
      },
    ],
    ...overrides,
  };
}

export function makeEvent(
  sequence: number,
  type: RunEvent["type"],
  overrides: Partial<RunEvent> = {},
): RunEvent {
  return {
    run_id: "r1",
    sequence,
    timestamp: NOW,
    type,
    node_id: null,
    status: null,
    payload: {},
    error: null,
    metrics: null,
    ...overrides,
  };
}

export function makeMessage(overrides: Partial<PlaygroundMessage> = {}): PlaygroundMessage {
  return {
    id: "m2",
    role: "assistant",
    content: "Employees get 25 days of leave [1].",
    status: "complete",
    run_id: "r1",
    citations: [
      {
        label: 1,
        chunk_id: "c1",
        document_id: "d1",
        document_name: "handbook.pdf",
        chunk_index: 4,
        score: 0.8123,
        excerpt: "Annual leave is 25 days.",
      },
    ],
    config: {},
    feedback: null,
    created_at: NOW,
    ...overrides,
  };
}
