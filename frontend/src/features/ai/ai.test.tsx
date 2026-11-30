import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { routes } from "@/app/routes";
import { tokenStorage } from "@/services/tokenStorage";
import { useAuthStore } from "@/stores/authStore";
import { knowledgeBase, project, user } from "@/test/fixtures";
import { json, mockApi, renderRoutes } from "@/test/utils";
import type { CopilotProposal } from "@/types/ai";
import type { FlowGraph } from "@/types/api";

const NOW = "2026-11-29T12:00:00Z";
const graph: FlowGraph = {
  schema_version: 1,
  nodes: [
    { id: "q", type: "core.input", config: {}, position: { x: 0, y: 0 } },
    { id: "o", type: "core.output", config: {}, position: { x: 200, y: 0 } },
  ],
  edges: [],
  viewport: {},
};
const flow = {
  id: "f9",
  project_id: "p1",
  name: "Triage",
  description: "",
  graph,
  latest_version: 1,
  created_at: NOW,
  updated_at: NOW,
};

const base = {
  "GET /auth/me": () => json(user),
  "GET /projects/p1": () => json(project),
  "GET /projects/p1/flows": () => json({ items: [] }),
  "GET /projects/p1/knowledge-bases": () => json({ items: [knowledgeBase] }),
  "GET /projects/p1/ai/status": () => json({ provider: "local", model: "demo", local_demo: true }),
  "GET /pipeline-presets": () =>
    json({
      items: [
        { id: "hybrid", name: "Hybrid", description: "", techniques: [], spec: { top_k: 4 } },
      ],
    }),
};

function copilotReply(proposals: CopilotProposal[]) {
  return () => json({ reply: "Here you go", proposals, provider: "gemini", model: "m" });
}

beforeEach(() => {
  sessionStorage.clear();
  tokenStorage.set("tok");
  useAuthStore.setState({ token: "tok", user: null });
});

async function openCopilot() {
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Open AI copilot" }));
  return user;
}

describe("copilot", () => {
  it("sends a message, renders the reply, the demo hint and proposals", async () => {
    const { calls } = mockApi({
      ...base,
      "POST /projects/p1/ai/copilot": copilotReply([
        {
          id: "pr1",
          kind: "navigate",
          title: "Open secrets",
          summary: "Go to secrets",
          payload: { path: "/projects/p1/secrets", label: "Secrets" },
        },
      ]),
    });
    renderRoutes(routes, "/projects/p1/flows");
    const user = await openCopilot();
    expect(await screen.findByText(/Demo mode/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Message"), "hello{Enter}");
    expect(await screen.findByText("Here you go")).toBeInTheDocument();
    expect(screen.getByText("Open secrets")).toBeInTheDocument();
    const post = calls.find((c) => c.path === "/projects/p1/ai/copilot");
    expect(post?.body).toEqual({ messages: [{ role: "user", content: "hello" }] });
  });

  it("applies a create_secret proposal; the value only goes to the secrets endpoint", async () => {
    const { calls } = mockApi({
      ...base,
      "POST /projects/p1/ai/copilot": copilotReply([
        {
          id: "pr2",
          kind: "create_secret",
          title: "Add OPENAI_API_KEY",
          summary: "Store key",
          payload: { name: "OPENAI_API_KEY", description: "OpenAI" },
        },
      ]),
      "POST /projects/p1/secrets": () => json({ id: "s1", name: "OPENAI_API_KEY" }, 201),
      "GET /projects/p1/secrets": () => json({ items: [] }),
    });
    renderRoutes(routes, "/projects/p1/flows");
    const user = await openCopilot();
    await user.type(screen.getByLabelText("Message"), "add secret{Enter}");
    const input = await screen.findByLabelText(/Value for OPENAI_API_KEY/);
    expect(input).toHaveAttribute("type", "password");
    expect(input).toHaveAttribute("autocomplete", "off");
    await user.type(input, "sk-super-secret");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("Applied")).toBeInTheDocument();
    const secretPost = calls.find((c) => c.method === "POST" && c.path === "/projects/p1/secrets");
    expect(secretPost?.body).toMatchObject({ name: "OPENAI_API_KEY", value: "sk-super-secret" });
    for (const c of calls.filter((c) => c.path.startsWith("/projects/p1/ai/"))) {
      expect(JSON.stringify(c.body ?? null)).not.toContain("sk-super-secret");
    }
    expect(sessionStorage.getItem("ragforge.copilot.p1") ?? "").not.toContain("sk-super-secret");
  });

  it("applies create_flow via the flows API and navigates to it", async () => {
    const { calls } = mockApi({
      ...base,
      "POST /projects/p1/ai/copilot": copilotReply([
        {
          id: "pr3",
          kind: "create_flow",
          title: "Triage flow",
          summary: "A router",
          payload: { name: "Triage", description: "", graph },
        },
      ]),
      "POST /projects/p1/flows": () => json(flow, 201),
      "GET /projects/p1/flows/f9": () => json(flow),
    });
    const { router } = renderRoutes(routes, "/projects/p1/flows");
    const user = await openCopilot();
    await user.type(screen.getByLabelText("Message"), "triage{Enter}");
    await user.click(await screen.findByRole("button", { name: "Apply" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects/p1/flows/f9"));
    const post = calls.find((c) => c.method === "POST" && c.path === "/projects/p1/flows");
    expect(post?.body).toMatchObject({ name: "Triage", graph });
  });

  it("renders generated code in the Code tab", async () => {
    mockApi({
      ...base,
      "POST /projects/p1/ai/code/generate": () =>
        json({
          code: "print('hi')",
          explanation: "Prints hi",
          language: "python",
          provider: "g",
          model: "m",
        }),
    });
    renderRoutes(routes, "/projects/p1/flows");
    const user = await openCopilot();
    await user.click(screen.getByRole("tab", { name: "Code" }));
    await user.type(screen.getByLabelText("What should the pipeline do?"), "say hi");
    await user.click(screen.getByRole("button", { name: "Generate code" }));
    expect(await screen.findByText("Prints hi")).toBeInTheDocument();
    expect(screen.getByLabelText("generated code")).toHaveTextContent("print('hi')");
    expect(screen.getByRole("button", { name: /Download \.py/ })).toBeInTheDocument();
  });
});

describe("generate flow dialog", () => {
  it("generates, shows issues and opens the flow in the builder", async () => {
    const { calls } = mockApi({
      ...base,
      "POST /projects/p1/ai/flows/generate": () =>
        json({
          name: "Triage",
          description: "",
          graph,
          explanation: "Routes tickets",
          issues: [
            {
              code: "x",
              message: "Output unused",
              severity: "warning",
              node_id: null,
              edge_id: null,
              field: null,
            },
          ],
          flow,
          provider: "gemini",
          model: "m",
        }),
      "GET /projects/p1/flows/f9": () => json(flow),
    });
    const { router } = renderRoutes(routes, "/projects/p1/flows");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Generate with AI/ }));
    await user.type(screen.getByLabelText("What should the flow do?"), "triage tickets");
    await user.click(await screen.findByRole("checkbox", { name: "Handbook" }));
    await user.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByText("Routes tickets")).toBeInTheDocument();
    expect(screen.getByText("2 nodes")).toBeInTheDocument();
    expect(screen.getByText("Output unused")).toBeInTheDocument();
    const post = calls.find((c) => c.path === "/projects/p1/ai/flows/generate");
    expect(post?.body).toMatchObject({
      prompt: "triage tickets",
      knowledge_base_ids: ["kb1"],
      create: true,
    });
    await user.click(screen.getByRole("button", { name: "Open in builder" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects/p1/flows/f9"));
  });
});
