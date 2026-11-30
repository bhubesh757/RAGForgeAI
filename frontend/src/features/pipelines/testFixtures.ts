/** Contract-P shaped fixtures for pipeline tests (tests only). */

import type {
  CompileResponse,
  PipelinePreset,
  PipelineRunResult,
  PipelineSpec,
  PipelineTopology,
} from "@/types/pipelines";

export const defaultSpec: PipelineSpec = {
  query_strategy: "none",
  num_queries: 3,
  retrieval: "vector",
  candidate_k: 20,
  top_k: 5,
  score_threshold: 0,
  rrf_k: 60,
  mmr: false,
  mmr_lambda: 0.7,
  rerank: "none",
  grade_documents: false,
  max_rewrites: 1,
  min_relevant: 1,
  compress_context: false,
  self_check: false,
  system_prompt: "Answer from the sources. Cite as [n].",
  provider: null,
  model: null,
  credential: null,
  max_tokens: 1024,
};

export const presets: PipelinePreset[] = [
  {
    id: "naive-similarity",
    name: "Naive similarity RAG",
    description: "Embed the question, take the top-k cosine matches.",
    techniques: ["similarity search"],
    spec: defaultSpec,
  },
  {
    id: "corrective-rag",
    name: "Corrective RAG (CRAG)",
    description: "Hybrid retrieval, grading and a rewrite loop.",
    techniques: ["hybrid", "RRF", "grading", "query rewrite loop"],
    spec: {
      ...defaultSpec,
      retrieval: "hybrid",
      rerank: "llm",
      grade_documents: true,
    },
  },
];

const stage = (id: string, label: string, technique = "") => ({
  id,
  label,
  technique,
  description: `${label} description`,
  kind: "stage" as const,
});

export const naiveTopology: PipelineTopology = {
  nodes: [
    { id: "__start__", label: "Start", technique: "", description: "", kind: "terminal" },
    stage("analyze_query", "Analyze query", "normalize"),
    stage("retrieve_vector", "Similarity search", "pgvector cosine"),
    stage("fuse_rrf", "Reciprocal rank fusion", "RRF"),
    stage("generate", "Generate answer", "LLM + citations"),
    { id: "__end__", label: "End", technique: "", description: "", kind: "terminal" },
  ],
  edges: [
    { source: "__start__", target: "analyze_query", conditional: false, label: null },
    { source: "analyze_query", target: "retrieve_vector", conditional: false, label: null },
    { source: "retrieve_vector", target: "fuse_rrf", conditional: false, label: null },
    { source: "fuse_rrf", target: "generate", conditional: false, label: null },
    { source: "generate", target: "__end__", conditional: false, label: null },
  ],
  layout: {
    __start__: { column: 0, row: 0 },
    analyze_query: { column: 1, row: 0 },
    retrieve_vector: { column: 2, row: 0 },
    fuse_rrf: { column: 3, row: 0 },
    generate: { column: 4, row: 0 },
    __end__: { column: 5, row: 0 },
  },
};

export const cragTopology: PipelineTopology = {
  nodes: [
    { id: "__start__", label: "Start", technique: "", description: "", kind: "terminal" },
    stage("analyze_query", "Analyze query"),
    stage("retrieve_vector", "Similarity search"),
    stage("retrieve_keyword", "Keyword search"),
    stage("fuse_rrf", "Reciprocal rank fusion"),
    stage("grade_documents", "Grade documents", "corrective RAG"),
    stage("rewrite_query", "Rewrite query"),
    stage("generate", "Generate answer"),
    { id: "__end__", label: "End", technique: "", description: "", kind: "terminal" },
  ],
  edges: [
    { source: "__start__", target: "analyze_query", conditional: false, label: null },
    { source: "analyze_query", target: "retrieve_vector", conditional: false, label: null },
    { source: "analyze_query", target: "retrieve_keyword", conditional: false, label: null },
    { source: "retrieve_vector", target: "fuse_rrf", conditional: false, label: null },
    { source: "retrieve_keyword", target: "fuse_rrf", conditional: false, label: null },
    { source: "fuse_rrf", target: "grade_documents", conditional: false, label: null },
    { source: "grade_documents", target: "generate", conditional: true, label: "continue" },
    { source: "grade_documents", target: "rewrite_query", conditional: true, label: "rewrite" },
    { source: "rewrite_query", target: "retrieve_vector", conditional: false, label: null },
    { source: "rewrite_query", target: "retrieve_keyword", conditional: false, label: null },
    { source: "generate", target: "__end__", conditional: false, label: null },
  ],
  layout: {
    __start__: { column: 0, row: 0 },
    analyze_query: { column: 1, row: 0 },
    retrieve_vector: { column: 2, row: 0 },
    retrieve_keyword: { column: 2, row: 1 },
    fuse_rrf: { column: 3, row: 0 },
    grade_documents: { column: 4, row: 0 },
    generate: { column: 5, row: 0 },
    rewrite_query: { column: 5, row: 1 },
    __end__: { column: 6, row: 0 },
  },
};

export const compiled = (topology: PipelineTopology): CompileResponse => ({
  topology,
  code: "from langgraph.graph import StateGraph\n\n# generated pipeline\n",
});

export const runResult: PipelineRunResult = {
  answer: "Employees get 25 vacation days [1].",
  citations: [
    {
      label: 1,
      chunk_id: "c1",
      document_id: "d1",
      document_name: "handbook.pdf",
      chunk_index: 2,
      score: 0.82,
      excerpt: "Vacation: 25 days per year.",
    },
  ],
  documents: [
    {
      chunk_id: "c1",
      document_name: "handbook.pdf",
      chunk_index: 2,
      score: 0.82,
      found_by: ["vector"],
      excerpt: "Vacation: 25 days per year.",
    },
  ],
  queries: ["vacation days"],
  rewrites: 0,
  groundedness: 0.9,
  grounded: true,
  provider: "local-demo",
  model: "demo-v1",
  finish_reason: "stop",
  duration_ms: 420,
  trace: [],
};

/** Encode SSE frames as a streamed `Response` body. */
export function sseResponse(frames: { event: string; data: unknown }[], status = 200): Response {
  const encoder = new TextEncoder();
  const text = frames.map((f) => `event: ${f.event}\ndata: ${JSON.stringify(f.data)}\n\n`).join("");
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      // Split mid-frame to exercise incremental parsing.
      const cut = Math.floor(text.length / 2);
      controller.enqueue(encoder.encode(text.slice(0, cut)));
      controller.enqueue(encoder.encode(text.slice(cut)));
      controller.close();
    },
  });
  return new Response(stream, { status, headers: { "Content-Type": "text/event-stream" } });
}
