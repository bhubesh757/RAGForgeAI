import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { routes } from "@/app/routes";
import {
  compiled,
  cragTopology,
  naiveTopology,
  presets,
  runResult,
  sseResponse,
} from "@/features/pipelines/testFixtures";
import { tokenStorage } from "@/services/tokenStorage";
import { useAuthStore } from "@/stores/authStore";
import { knowledgeBase, project, user } from "@/test/fixtures";
import { json, mockApi, renderRoutes } from "@/test/utils";
import type { PipelineSpec } from "@/types/pipelines";

beforeEach(() => {
  tokenStorage.set("tok");
  useAuthStore.setState({ token: "tok", user: null });
});

function mockStudio(extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    "GET /auth/me": () => json(user),
    "GET /projects/p1": () => json(project),
    "GET /pipeline-presets": () => json({ items: presets }),
    "GET /projects/p1/pipelines": () => json({ items: [] }),
    "GET /projects/p1/knowledge-bases": () => json({ items: [knowledgeBase] }),
    "POST /pipelines/compile": ({ body }) => {
      const { spec } = body as { spec: PipelineSpec };
      return json(compiled(spec.grade_documents ? cragTopology : naiveTopology));
    },
    "POST /projects/p1/pipeline-runs/stream": () =>
      sseResponse([
        { event: "node_started", data: { type: "node_started", node: "analyze_query" } },
        {
          event: "node_finished",
          data: {
            type: "node_finished",
            node: "analyze_query",
            duration_ms: 2,
            summary: { queries: ["vacation days"] },
          },
        },
        { event: "result", data: runResult },
      ]),
    ...extra,
  });
}

describe("pipeline studio", () => {
  it("is linked from the project navigation", async () => {
    mockStudio();
    renderRoutes(routes, "/projects/p1/pipelines");
    const nav = await screen.findByRole("navigation", { name: "Project" });
    expect(within(nav).getByRole("link", { name: "Pipelines" })).toHaveAttribute(
      "href",
      "/projects/p1/pipelines",
    );
  });

  it("renders presets, compiles the selected one and runs it live", async () => {
    const { calls } = mockStudio();
    renderRoutes(routes, "/projects/p1/pipelines");

    const gallery = await screen.findByRole("list", { name: "Presets" });
    expect(within(gallery).getByText("Naive similarity RAG")).toBeInTheDocument();
    expect(within(gallery).getByText("query rewrite loop")).toBeInTheDocument();

    // The first preset is compiled and drawn.
    expect(await screen.findByTestId("pipeline-node-retrieve_vector")).toBeInTheDocument();
    expect(screen.queryByTestId("pipeline-node-rewrite_query")).not.toBeInTheDocument();

    // Selecting CRAG recompiles with its spec and shows the rewrite loop.
    await userEvent.click(within(gallery).getByRole("button", { name: /Corrective RAG/ }));
    expect(await screen.findByTestId("pipeline-node-rewrite_query")).toBeInTheDocument();
    const compileBodies = calls
      .filter((c) => c.path === "/pipelines/compile")
      .map((c) => (c.body as { spec: PipelineSpec }).spec);
    expect(compileBodies.at(-1)).toMatchObject({ grade_documents: true, retrieval: "hybrid" });
    expect(screen.getByLabelText("Retrieval mode")).toHaveValue("hybrid");

    // Stage details open from the keyboard-accessible stage list.
    await userEvent.click(
      within(screen.getByRole("group", { name: "Pipeline stages" })).getByRole("button", {
        name: "Grade documents",
      }),
    );
    expect(
      screen.getByRole("region", { name: "Stage details: Grade documents" }),
    ).toBeInTheDocument();

    // Run streams the trace and shows the answer.
    expect(screen.getByLabelText("Knowledge base")).toHaveValue("kb1");
    await userEvent.type(screen.getByLabelText("Question"), "How many vacation days?");
    await userEvent.click(screen.getByRole("button", { name: "Run" }));

    const result = await screen.findByRole("region", { name: "Run result" });
    expect(within(result).getByText(/Employees get 25 vacation days/)).toBeInTheDocument();
    expect(within(result).getByText("groundedness 0.900")).toBeInTheDocument();
    expect(screen.getByText("Pipeline finished.")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByTestId("pipeline-node-analyze_query")).toHaveAttribute(
        "data-status",
        "done",
      ),
    );

    const run = calls.find((c) => c.path === "/projects/p1/pipeline-runs/stream");
    expect(run?.body).toMatchObject({
      question: "How many vacation days?",
      knowledge_base_id: "kb1",
      spec: { grade_documents: true },
    });

    // Deploy needs a saved pipeline.
    expect(screen.getByRole("button", { name: /Deploy/ })).toBeDisabled();
  });

  it("compare mode runs the naive baseline side by side", async () => {
    const { calls } = mockStudio();
    renderRoutes(routes, "/projects/p1/pipelines");
    const gallery = await screen.findByRole("list", { name: "Presets" });
    await userEvent.click(within(gallery).getByRole("button", { name: /Corrective RAG/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Compare with naive similarity/ }));
    await userEvent.type(screen.getByLabelText("Question"), "Vacation?");
    await userEvent.click(screen.getByRole("button", { name: "Run" }));

    const comparison = await screen.findByRole("region", { name: "Comparison" });
    expect(await within(comparison).findByText("context overlap 100%")).toBeInTheDocument();
    const specs = calls
      .filter((c) => c.path === "/projects/p1/pipeline-runs/stream")
      .map((c) => (c.body as { spec: PipelineSpec }).spec);
    expect(specs.map((spec) => spec.grade_documents)).toEqual([true, false]);
  });

  it("saves the pipeline and deploys it through a generated flow", async () => {
    const saved = {
      id: "pl1",
      name: "Naive similarity RAG",
      description: "Embed the question, take the top-k cosine matches.",
      spec: presets[0]!.spec,
      knowledge_base_id: "kb1",
      created_at: "2026-11-30T00:00:00Z",
      updated_at: "2026-11-30T00:00:00Z",
    };
    let list: unknown[] = [];
    const { calls } = mockStudio({
      "GET /projects/p1/pipelines": () => json({ items: list }),
      "POST /projects/p1/pipelines": () => {
        list = [saved];
        return json(saved, 201);
      },
      "POST /projects/p1/pipelines/pl1/flow": () =>
        json({ id: "f9", name: "Naive similarity RAG", latest_version: 1 }),
      "POST /projects/p1/deployments": () =>
        json({
          id: "dep1",
          name: "Naive similarity RAG",
          invoke_url: "http://localhost/api/v1/public/deployments/naive/invoke",
        }),
    });
    renderRoutes(routes, "/projects/p1/pipelines");
    await screen.findByTestId("pipeline-node-generate");

    await userEvent.click(screen.getByRole("button", { name: /Save/ }));
    const dialog = await screen.findByRole("dialog", { name: "Save new pipeline" });
    expect(within(dialog).getByLabelText("Name")).toHaveValue("Naive similarity RAG");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(
      calls.find((c) => c.method === "POST" && c.path === "/projects/p1/pipelines")?.body,
    ).toMatchObject({ name: "Naive similarity RAG", knowledge_base_id: "kb1" });

    const deploy = screen.getByRole("button", { name: /Deploy/ });
    await waitFor(() => expect(deploy).toBeEnabled());
    await userEvent.click(deploy);
    const deployDialog = await screen.findByRole("dialog", { name: "Deploy pipeline" });
    await userEvent.click(within(deployDialog).getByRole("button", { name: "Deploy" }));
    expect(
      await within(deployDialog).findByText(
        "http://localhost/api/v1/public/deployments/naive/invoke",
      ),
    ).toBeInTheDocument();
    expect(
      within(deployDialog).getByRole("link", { name: "Open flow in builder" }),
    ).toHaveAttribute("href", "/projects/p1/flows/f9");
    expect(calls.find((c) => c.path === "/projects/p1/deployments")?.body).toEqual({
      flow_id: "f9",
      name: "Naive similarity RAG",
    });
  });
});
