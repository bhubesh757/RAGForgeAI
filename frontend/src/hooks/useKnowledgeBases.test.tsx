import { QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

import { createQueryClient } from "@/app/queryClient";
import { DOCUMENT_POLL_INTERVAL_MS } from "@/config/constants";
import { queryKeys } from "@/hooks/queryKeys";
import { useDocuments } from "@/hooks/useKnowledgeBases";
import { knowledgeBase, makeDocument, project } from "@/test/fixtures";
import { json, mockApi } from "@/test/utils";

describe("useDocuments", () => {
  it("refreshes knowledge base counts once ingestion finishes", async () => {
    const statuses = ["processing", "indexed"] as const;
    let call = 0;
    const docsPath = `/projects/${project.id}/knowledge-bases/${knowledgeBase.id}/documents`;
    mockApi({
      [`GET ${docsPath}`]: () => {
        const status = statuses[Math.min(call, statuses.length - 1)];
        call += 1;
        return json({ items: [makeDocument({ status })] });
      },
    });
    const client = createQueryClient();
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );

    const { result } = renderHook(() => useDocuments(project.id, knowledgeBase.id), { wrapper });

    await waitFor(() => expect(result.current.data?.[0]?.status).toBe("processing"));
    expect(invalidate).not.toHaveBeenCalled();
    await waitFor(() => expect(result.current.data?.[0]?.status).toBe("indexed"), {
      timeout: DOCUMENT_POLL_INTERVAL_MS * 3,
    });
    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({
        queryKey: queryKeys.knowledgeBases(project.id),
        exact: true,
      }),
    );
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: queryKeys.knowledgeBase(project.id, knowledgeBase.id),
      exact: true,
    });
  });
});
