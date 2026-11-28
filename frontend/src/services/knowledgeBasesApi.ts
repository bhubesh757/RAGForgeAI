/** Knowledge base, document, chunk and search endpoints. */

import { request } from "@/services/http";
import type {
  Chunk,
  KbDocument,
  KnowledgeBase,
  KnowledgeBaseCreateInput,
  ListResponse,
  RetrievalResult,
  SearchRequest,
} from "@/types/api";

const kbPath = (projectId: string) => `/projects/${projectId}/knowledge-bases`;
const docsPath = (projectId: string, kbId: string) => `${kbPath(projectId)}/${kbId}/documents`;

export const knowledgeBasesApi = {
  list: (projectId: string) => request<ListResponse<KnowledgeBase>>(kbPath(projectId)),
  get: (projectId: string, kbId: string) => request<KnowledgeBase>(`${kbPath(projectId)}/${kbId}`),
  create: (projectId: string, body: KnowledgeBaseCreateInput) =>
    request<KnowledgeBase>(kbPath(projectId), { method: "POST", body }),
  remove: (projectId: string, kbId: string) =>
    request<void>(`${kbPath(projectId)}/${kbId}`, { method: "DELETE" }),
  search: (projectId: string, kbId: string, body: SearchRequest) =>
    request<RetrievalResult>(`${kbPath(projectId)}/${kbId}/search`, { method: "POST", body }),
};

export const documentsApi = {
  list: (projectId: string, kbId: string) =>
    request<ListResponse<KbDocument>>(docsPath(projectId, kbId)),
  upload: (projectId: string, kbId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<KbDocument>(docsPath(projectId, kbId), { method: "POST", body: form });
  },
  remove: (projectId: string, kbId: string, documentId: string) =>
    request<void>(`${docsPath(projectId, kbId)}/${documentId}`, { method: "DELETE" }),
  reindex: (projectId: string, kbId: string, documentId: string) =>
    request<KbDocument>(`${docsPath(projectId, kbId)}/${documentId}/reindex`, { method: "POST" }),
  chunks: (projectId: string, kbId: string, documentId: string) =>
    request<ListResponse<Chunk>>(`${docsPath(projectId, kbId)}/${documentId}/chunks`),
};
