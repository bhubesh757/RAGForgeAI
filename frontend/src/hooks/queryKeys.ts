/** Centralized TanStack Query keys so invalidation stays consistent. */

export const queryKeys = {
  me: ["me"] as const,
  projects: ["projects"] as const,
  project: (projectId: string) => ["projects", projectId] as const,
  overview: (projectId: string) => ["projects", projectId, "overview"] as const,
  knowledgeBases: (projectId: string) => ["projects", projectId, "knowledge-bases"] as const,
  knowledgeBase: (projectId: string, kbId: string) =>
    ["projects", projectId, "knowledge-bases", kbId] as const,
  documents: (projectId: string, kbId: string) =>
    ["projects", projectId, "knowledge-bases", kbId, "documents"] as const,
  chunks: (projectId: string, kbId: string, documentId: string) =>
    ["projects", projectId, "knowledge-bases", kbId, "documents", documentId, "chunks"] as const,
  flows: (projectId: string) => ["projects", projectId, "flows"] as const,
  flow: (projectId: string, flowId: string) => ["projects", projectId, "flows", flowId] as const,
  flowVersions: (projectId: string, flowId: string) =>
    ["projects", projectId, "flows", flowId, "versions"] as const,
  runs: (projectId: string) => ["projects", projectId, "runs"] as const,
  run: (projectId: string, runId: string) => ["projects", projectId, "runs", runId] as const,
  sessions: (projectId: string) => ["projects", projectId, "playground", "sessions"] as const,
  messages: (projectId: string, sessionId: string) =>
    ["projects", projectId, "playground", "sessions", sessionId, "messages"] as const,
  nodeTypes: ["node-types"] as const,
  embeddingProviders: ["embedding-providers"] as const,
  llmProviders: ["llm-providers"] as const,
};
