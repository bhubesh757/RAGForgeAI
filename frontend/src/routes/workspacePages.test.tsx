import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { routes } from "@/app/routes";
import { tokenStorage } from "@/services/tokenStorage";
import { useAuthStore } from "@/stores/authStore";
import {
  knowledgeBase,
  makeMessage,
  makeRunDetail,
  nodeDefinitions,
  project,
  user,
} from "@/test/fixtures";
import { json, mockApi, renderRoutes } from "@/test/utils";
import type { Flow, FlowGraph } from "@/types/api";

const NOW = "2026-11-28T12:00:00Z";

const savedGraph: FlowGraph = {
  schema_version: 1,
  nodes: [
    {
      id: "input_1",
      type: "core.input",
      config: { name: "question" },
      label: null,
      position: { x: 0, y: 0 },
      ui: {},
    },
  ],
  edges: [],
  viewport: {},
};

const flow: Flow = {
  id: "f1",
  project_id: "p1",
  name: "Support bot",
  description: "",
  graph: savedGraph,
  latest_version: 0,
  created_at: NOW,
  updated_at: NOW,
};

const common = {
  "GET /auth/me": () => json(user),
  "GET /projects/p1": () => json(project),
  "GET /node-types": () => json({ items: nodeDefinitions }),
  "GET /projects/p1/knowledge-bases": () => json({ items: [knowledgeBase] }),
  "GET /projects/p1/secrets": () => json({ items: [] }),
  "GET /projects/p1/mcp-servers": () => json({ items: [] }),
  "GET /projects/p1/providers": () => json({ llm: [], embedding: [] }),
  "GET /llm-providers": () =>
    json({
      items: [
        {
          id: "local-extractive",
          display_name: "Local extractive",
          models: ["extractive"],
          default_model: "extractive",
          configured: true,
          local_demo: true,
        },
      ],
    }),
};

beforeEach(() => {
  tokenStorage.set("tok");
  useAuthStore.setState({ token: "tok", user: null });
});

describe("flow builder", () => {
  it("loads the saved graph, adds a node, saves and validates with actionable issues", async () => {
    const { calls } = mockApi({
      ...common,
      "GET /projects/p1/flows/f1": () => json(flow),
      "PUT /projects/p1/flows/f1": ({ body }) =>
        json({ ...flow, graph: (body as { graph: FlowGraph }).graph }),
      "POST /projects/p1/flows/f1/validate": () =>
        json({
          valid: false,
          issues: [
            {
              code: "missing_input",
              message: "Output needs a value.",
              severity: "error",
              node_id: "output_1",
              edge_id: null,
              field: null,
            },
          ],
        }),
    });
    renderRoutes(routes, "/projects/p1/flows/f1");

    expect(await screen.findByText("Support bot")).toBeInTheDocument();
    expect(screen.getByText("All changes saved")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Save/ })).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: "Add Output" }));
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    const inspector = screen.getByRole("complementary", { name: "Node configuration" });
    expect(within(inspector).getByText("output_1 · core.output v1")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Save/ }));
    await waitFor(() => expect(screen.getByText("All changes saved")).toBeInTheDocument());
    const put = calls.find((c) => c.method === "PUT");
    expect(
      (put?.body as { graph: FlowGraph }).graph.nodes.map((n) => [n.id, n.type, n.config]),
    ).toEqual([
      ["input_1", "core.input", { name: "question" }],
      ["output_1", "core.output", { name: "output" }],
    ]);

    await userEvent.click(screen.getByRole("button", { name: /Validate/ }));
    expect(await screen.findByText(/1 validation error/)).toBeInTheDocument();
    expect(within(inspector).getByText("Output needs a value.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(
      screen.queryByRole("complementary", { name: "Node configuration" }),
    ).not.toBeInTheDocument();
  });
});

describe("playground", () => {
  it("asks a question with the selected knowledge base and config, then shows the cited answer", async () => {
    const session = {
      id: "s1",
      project_id: "p1",
      title: "Session 1",
      knowledge_base_id: "kb1",
      created_at: NOW,
      updated_at: NOW,
    };
    let answered = false;
    const userMessage = makeMessage({
      id: "m1",
      role: "user",
      content: "How much leave?",
      run_id: null,
      citations: [],
    });
    const { calls } = mockApi({
      ...common,
      "GET /projects/p1/playground/sessions": () => json({ items: [session] }),
      "GET /projects/p1/playground/sessions/s1/messages": () =>
        json({ items: answered ? [userMessage, makeMessage()] : [] }),
      "POST /projects/p1/playground/sessions/s1/messages": () => {
        answered = true;
        return json(
          {
            user_message: userMessage,
            assistant_message: makeMessage({ status: "pending", content: "" }),
            run: makeRunDetail({ source: "playground" }),
          },
          202,
        );
      },
      "GET /projects/p1/runs/r1": () => json(makeRunDetail({ source: "playground" })),
    });
    renderRoutes(routes, "/projects/p1/playground");

    expect(await screen.findByText("Ask a question about your documents.")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Knowledge base")).toHaveValue("kb1"));
    await userEvent.clear(screen.getByLabelText("Top K"));
    await userEvent.type(screen.getByLabelText("Top K"), "3");
    await userEvent.type(screen.getByLabelText("Question"), "How much leave?{Enter}");

    expect(await screen.findByText("Employees get 25 days of leave [1].")).toBeInTheDocument();
    expect(screen.getByText("Annual leave is 25 days.")).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST");
    expect(post?.body).toEqual({
      question: "How much leave?",
      knowledge_base_id: "kb1",
      config: { top_k: 3, score_threshold: 0, no_answer_behavior: "refuse" },
    });
  });
});
