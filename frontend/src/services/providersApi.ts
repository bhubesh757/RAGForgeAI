/** Embedding and LLM provider catalog endpoints (global and project-scoped). */

import { request } from "@/services/http";
import type {
  EmbeddingProvider,
  ListResponse,
  LlmProvider,
  ProjectEmbeddingProvider,
  ProjectLlmProvider,
} from "@/types/api";

/** `GET /projects/{id}/providers`: `configured` reflects project secrets. */
export interface ProjectProviders {
  llm: ProjectLlmProvider[];
  embedding: ProjectEmbeddingProvider[];
}

export const providersApi = {
  embedding: () => request<ListResponse<EmbeddingProvider>>("/embedding-providers"),
  llm: () => request<ListResponse<LlmProvider>>("/llm-providers"),
  forProject: (projectId: string) => request<ProjectProviders>(`/projects/${projectId}/providers`),
};
