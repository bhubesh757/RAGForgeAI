/** Embedding and LLM provider catalog endpoints. */

import { request } from "@/services/http";
import type { EmbeddingProvider, ListResponse, LlmProvider } from "@/types/api";

export const providersApi = {
  embedding: () => request<ListResponse<EmbeddingProvider>>("/embedding-providers"),
  llm: () => request<ListResponse<LlmProvider>>("/llm-providers"),
};
