import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { DocumentsPanel } from "@/features/knowledge/DocumentsPanel";
import { makeDocument } from "@/test/fixtures";
import { apiError, json, mockApi, renderWithProviders } from "@/test/utils";

const base = "/projects/p1/knowledge-bases/kb1/documents";

describe("DocumentsPanel", () => {
  it("lists documents with status and shows failure reasons with a retry action", async () => {
    const failed = makeDocument({
      id: "d2",
      filename: "broken.pdf",
      status: "failed",
      error_message: "No extractable text.",
      chunk_count: 0,
      indexed_at: null,
    });
    const { calls } = mockApi({
      [`GET ${base}`]: () => json({ items: [makeDocument(), failed] }),
      [`POST ${base}/d2/reindex`]: () => json({ ...failed, status: "queued" }, 202),
      "GET /projects/p1/knowledge-bases/kb1": () => json({}),
    });
    renderWithProviders(<DocumentsPanel projectId="p1" kbId="kb1" />);
    expect(await screen.findByText("handbook.pdf")).toBeInTheDocument();
    expect(screen.getByText("No extractable text.")).toBeInTheDocument();
    expect(screen.getByText("indexed")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Retry broken.pdf" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.path === `${base}/d2/reindex`)).toBe(true),
    );
  });

  it("rejects unsupported files before uploading and surfaces server 415 errors", async () => {
    const { calls } = mockApi({
      [`GET ${base}`]: () => json({ items: [] }),
      [`POST ${base}`]: () =>
        apiError(415, "unsupported_media_type", "File signature does not match .pdf."),
      "GET /projects/p1/knowledge-bases/kb1": () => json({}),
    });
    renderWithProviders(<DocumentsPanel projectId="p1" kbId="kb1" />);
    expect(await screen.findByText("No documents yet")).toBeInTheDocument();

    const input = screen.getByLabelText("Upload documents");
    await userEvent.upload(input, [new File(["x"], "virus.exe"), new File(["%PDF"], "fake.pdf")], {
      applyAccept: false,
    });

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("virus.exe: unsupported file type");
    expect(alert).toHaveTextContent("fake.pdf: File signature does not match .pdf.");
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(1);
  });
});
