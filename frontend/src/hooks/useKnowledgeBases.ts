/** Knowledge base, document, chunk and search queries/mutations. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { DOCUMENT_POLL_INTERVAL_MS } from "@/config/constants";
import { queryKeys } from "@/hooks/queryKeys";
import { documentsApi, knowledgeBasesApi } from "@/services/knowledgeBasesApi";
import type {
  DocumentStatus,
  KbDocument,
  KnowledgeBaseCreateInput,
  SearchRequest,
} from "@/types/api";

const ACTIVE_DOCUMENT_STATUSES: ReadonlySet<DocumentStatus> = new Set(["queued", "processing"]);

/** Whether any document is still being ingested (drives polling). */
export function hasActiveDocuments(documents: KbDocument[] | undefined): boolean {
  return (documents ?? []).some((doc) => ACTIVE_DOCUMENT_STATUSES.has(doc.status));
}

export function useKnowledgeBases(projectId: string) {
  return useQuery({
    queryKey: queryKeys.knowledgeBases(projectId),
    queryFn: () => knowledgeBasesApi.list(projectId),
    select: (r) => r.items,
  });
}

export function useKnowledgeBase(projectId: string, kbId: string) {
  return useQuery({
    queryKey: queryKeys.knowledgeBase(projectId, kbId),
    queryFn: () => knowledgeBasesApi.get(projectId, kbId),
  });
}

export function useCreateKnowledgeBase(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: KnowledgeBaseCreateInput) => knowledgeBasesApi.create(projectId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.knowledgeBases(projectId) }),
  });
}

export function useDeleteKnowledgeBase(projectId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (kbId: string) => knowledgeBasesApi.remove(projectId, kbId),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.knowledgeBases(projectId) }),
  });
}

export function useDocuments(projectId: string, kbId: string) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: queryKeys.documents(projectId, kbId),
    queryFn: () => documentsApi.list(projectId, kbId),
    select: (r) => r.items,
    refetchInterval: (q) =>
      hasActiveDocuments(q.state.data?.items) ? DOCUMENT_POLL_INTERVAL_MS : false,
  });

  // When ingestion finishes, KB-level counts (documents/chunks) changed: refresh them.
  const active = hasActiveDocuments(query.data);
  const wasActive = useRef(active);
  useEffect(() => {
    if (wasActive.current && !active) {
      void client.invalidateQueries({ queryKey: queryKeys.knowledgeBases(projectId), exact: true });
      void client.invalidateQueries({
        queryKey: queryKeys.knowledgeBase(projectId, kbId),
        exact: true,
      });
    }
    wasActive.current = active;
  }, [active, client, projectId, kbId]);

  return query;
}

/** Invalidate everything that depends on a KB's documents (list, KB counts). */
function useInvalidateDocuments(projectId: string, kbId: string) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.documents(projectId, kbId) }),
      client.invalidateQueries({ queryKey: queryKeys.knowledgeBase(projectId, kbId), exact: true }),
      client.invalidateQueries({ queryKey: queryKeys.knowledgeBases(projectId), exact: true }),
    ]);
}

export function useUploadDocument(projectId: string, kbId: string) {
  const invalidate = useInvalidateDocuments(projectId, kbId);
  return useMutation({
    mutationFn: (file: File) => documentsApi.upload(projectId, kbId, file),
    onSettled: invalidate,
  });
}

export function useReindexDocument(projectId: string, kbId: string) {
  const invalidate = useInvalidateDocuments(projectId, kbId);
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.reindex(projectId, kbId, documentId),
    onSuccess: invalidate,
  });
}

export function useDeleteDocument(projectId: string, kbId: string) {
  const invalidate = useInvalidateDocuments(projectId, kbId);
  return useMutation({
    mutationFn: (documentId: string) => documentsApi.remove(projectId, kbId, documentId),
    onSuccess: invalidate,
  });
}

export function useChunks(projectId: string, kbId: string, documentId: string | null) {
  return useQuery({
    queryKey: queryKeys.chunks(projectId, kbId, documentId ?? ""),
    queryFn: () => documentsApi.chunks(projectId, kbId, documentId ?? ""),
    select: (r) => r.items,
    enabled: documentId !== null,
  });
}

export function useSearchKnowledgeBase(projectId: string, kbId: string) {
  return useMutation({
    mutationFn: (body: SearchRequest) => knowledgeBasesApi.search(projectId, kbId, body),
  });
}
