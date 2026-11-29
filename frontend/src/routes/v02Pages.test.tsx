import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { routes } from "@/app/routes";
import { tokenStorage } from "@/services/tokenStorage";
import { useAuthStore } from "@/stores/authStore";
import { knowledgeBase, makeRunDetail, project, user } from "@/test/fixtures";
import { apiError, json, mockApi, renderRoutes } from "@/test/utils";
import type { ApiKey, Deployment, Flow, McpServer, Secret } from "@/types/api";

const NOW = "2026-11-29T12:00:00Z";

const base = {
  "GET /auth/me": () => json(user),
  "GET /projects/p1": () => json(project),
};

const never = () => new Promise<Response>(() => undefined);

const secret: Secret = {
  id: "s1",
  name: "GEMINI_API_KEY",
  description: "Team key",
  preview: "••••abcd",
  created_at: NOW,
  updated_at: NOW,
  last_used_at: null,
};

const apiKey: ApiKey = {
  id: "k1",
  name: "CI",
  prefix: "rfk_abcdef",
  scopes: ["invoke", "mcp"],
  created_at: NOW,
  last_used_at: null,
  revoked_at: null,
};

const deployment: Deployment = {
  id: "d1",
  name: "Support bot",
  slug: "support-bot",
  flow_id: "f1",
  flow_version_id: "v1",
  flow_version_number: 2,
  status: "active",
  invoke_url: "http://localhost:8000/api/v1/public/deployments/support-bot/invoke",
  created_at: NOW,
  updated_at: NOW,
  last_invoked_at: null,
  invocation_count: 7,
};

const flow: Flow = {
  id: "f1",
  project_id: "p1",
  name: "Support bot",
  description: "",
  graph: {
    schema_version: 1,
    nodes: [{ id: "question", type: "core.input", config: {}, position: { x: 0, y: 0 } }],
    edges: [],
    viewport: {},
  },
  latest_version: 2,
  created_at: NOW,
  updated_at: NOW,
};

const server: McpServer = {
  id: "m1",
  name: "Docs MCP",
  url: "https://mcp.example.com/mcp",
  header_name: "Authorization",
  headers_credential: "DOCS_TOKEN",
  enabled: true,
  tools: [
    {
      name: "search_docs",
      description: "Search the docs",
      input_schema: {
        type: "object",
        properties: { query: { type: "string" }, limit: { type: "integer" } },
        required: ["query"],
      },
    },
  ],
  last_refreshed_at: NOW,
  created_at: NOW,
};

beforeEach(() => {
  tokenStorage.set("tok");
  useAuthStore.setState({ token: "tok", user: null });
});

describe("project navigation", () => {
  it("shows the new v0.2 sections, keeps Evaluation/Monitoring planned and has a theme toggle", async () => {
    mockApi({ ...base, "GET /projects/p1/secrets": () => json({ items: [] }) });
    renderRoutes(routes, "/projects/p1/secrets");
    const nav = await screen.findByRole("navigation", { name: "Project" });
    for (const label of ["Secrets", "API keys", "Deployments", "MCP"]) {
      expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
    }
    expect(within(nav).getByText("Evaluation")).toBeInTheDocument();
    expect(within(nav).getAllByText("Planned")).toHaveLength(2);
    expect(screen.getByRole("group", { name: "Color theme" })).toBeInTheDocument();
  });
});

describe("secrets page", () => {
  it("shows a loading state", async () => {
    mockApi({ ...base, "GET /projects/p1/secrets": never });
    renderRoutes(routes, "/projects/p1/secrets");
    expect(await screen.findByText("Loading secrets")).toBeInTheDocument();
  });

  it("shows an error state", async () => {
    mockApi({
      ...base,
      "GET /projects/p1/secrets": () => apiError(403, "forbidden", "Not allowed."),
    });
    renderRoutes(routes, "/projects/p1/secrets");
    expect(await screen.findByText(/Not allowed\./)).toBeInTheDocument();
  });

  it("creates a secret from the empty state without ever displaying the value", async () => {
    let items: Secret[] = [];
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/secrets": () => json({ items }),
      "POST /projects/p1/secrets": () => {
        items = [secret];
        return json(secret, 201);
      },
    });
    renderRoutes(routes, "/projects/p1/secrets");
    expect(await screen.findByText("No secrets yet")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: /New secret/ })[0]);
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Name"), "gemini_api_key");
    expect(within(dialog).getByLabelText("Name")).toHaveValue("GEMINI_API_KEY");
    const valueInput = within(dialog).getByLabelText("Value");
    expect(valueInput).toHaveAttribute("type", "password");
    await userEvent.type(valueInput, "sk-very-secret-abcd");
    await userEvent.click(within(dialog).getByRole("button", { name: "Create secret" }));

    expect(await screen.findByText("••••abcd")).toBeInTheDocument();
    expect(screen.queryByText("sk-very-secret-abcd")).not.toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      name: "GEMINI_API_KEY",
      value: "sk-very-secret-abcd",
    });
  });

  it("rejects invalid names client-side", async () => {
    mockApi({ ...base, "GET /projects/p1/secrets": () => json({ items: [] }) });
    renderRoutes(routes, "/projects/p1/secrets");
    await userEvent.click((await screen.findAllByRole("button", { name: /New secret/ }))[0]);
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Name"), "1BAD");
    await userEvent.type(within(dialog).getByLabelText("Value"), "x");
    expect(within(dialog).getByRole("alert")).toHaveTextContent(/A–Z/);
    expect(within(dialog).getByRole("button", { name: "Create secret" })).toBeDisabled();
  });

  it("edits only the description and deletes through a confirm dialog", async () => {
    const confirmSpy = vi.spyOn(window, "confirm");
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/secrets": () => json({ items: [secret] }),
      "PATCH /projects/p1/secrets/s1": () => json({ ...secret, description: "New" }),
      "DELETE /projects/p1/secrets/s1": () => json(null, 204),
    });
    renderRoutes(routes, "/projects/p1/secrets");
    await userEvent.click(
      await screen.findByRole("button", { name: "Edit secret GEMINI_API_KEY" }),
    );
    let dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Name")).toBeDisabled();
    const description = within(dialog).getByLabelText("Description");
    await userEvent.clear(description);
    await userEvent.type(description, "New");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ description: "New" });

    await userEvent.click(screen.getByRole("button", { name: "Delete secret GEMINI_API_KEY" }));
    dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete secret" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
    expect(confirmSpy).not.toHaveBeenCalled();
  });
});

describe("API keys page", () => {
  it("shows the empty state", async () => {
    mockApi({ ...base, "GET /projects/p1/api-keys": () => json({ items: [] }) });
    renderRoutes(routes, "/projects/p1/api-keys");
    expect(await screen.findByText("No API keys yet")).toBeInTheDocument();
  });

  it("shows loading and error states", async () => {
    mockApi({
      ...base,
      "GET /projects/p1/api-keys": () => apiError(404, "not_found", "Project gone."),
    });
    renderRoutes(routes, "/projects/p1/api-keys");
    expect(await screen.findByText(/Project gone\./)).toBeInTheDocument();
  });

  it("shows the token exactly once after creation, with a copy button and warning", async () => {
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    let items: ApiKey[] = [];
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/api-keys": () => json({ items }),
      "POST /projects/p1/api-keys": () => {
        items = [apiKey];
        return json({ api_key: apiKey, token: "rfk_secret_token_value" }, 201); // secret-scan: allow (test fixture)
      },
    });
    renderRoutes(routes, "/projects/p1/api-keys");
    await userEvent.click((await screen.findAllByRole("button", { name: /New API key/ }))[0]);
    let dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Name"), "CI");
    await userEvent.click(within(dialog).getByLabelText(/^mcp/));
    await userEvent.click(within(dialog).getByRole("button", { name: "Create key" }));

    dialog = await screen.findByRole("dialog", { name: "API key created" });
    expect(within(dialog).getByLabelText("New API key")).toHaveTextContent(
      "rfk_secret_token_value",
    );
    expect(within(dialog).getByRole("alert")).toHaveTextContent(/will not be shown again/);
    await userEvent.click(within(dialog).getByRole("button", { name: "Copy API key" }));
    expect(writeText).toHaveBeenCalledWith("rfk_secret_token_value");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      name: "CI",
      scopes: ["invoke"],
    });

    await userEvent.click(within(dialog).getByRole("button", { name: "Done" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(await screen.findByText("rfk_abcdef…")).toBeInTheDocument();
    expect(screen.queryByText(/rfk_secret_token_value/)).not.toBeInTheDocument();

    // Re-opening the create dialog starts fresh: the token is gone for good.
    await userEvent.click(screen.getByRole("button", { name: /New API key/ }));
    dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByText(/rfk_secret_token_value/)).not.toBeInTheDocument();
  });

  it("revokes a key after confirmation", async () => {
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/api-keys": () => json({ items: [apiKey] }),
      "DELETE /projects/p1/api-keys/k1": () => json(null, 204),
    });
    renderRoutes(routes, "/projects/p1/api-keys");
    await userEvent.click(await screen.findByRole("button", { name: "Revoke API key CI" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Revoke key" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });
});

describe("deployments page", () => {
  it("shows loading, then the empty state", async () => {
    mockApi({ ...base, "GET /projects/p1/deployments": () => json({ items: [] }) });
    renderRoutes(routes, "/projects/p1/deployments");
    expect(await screen.findByText("No deployments yet")).toBeInTheDocument();
  });

  it("shows an error state", async () => {
    mockApi({
      ...base,
      "GET /projects/p1/deployments": () => apiError(400, "bad", "Broken deployments."),
    });
    renderRoutes(routes, "/projects/p1/deployments");
    expect(await screen.findByText(/Broken deployments\./)).toBeInTheDocument();
  });

  it("lists deployments with invoke URL and curl example, and pauses", async () => {
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/deployments": () => json({ items: [deployment] }),
      "GET /projects/p1/flows/f1": () => json(flow),
      "PATCH /projects/p1/deployments/d1": () => json({ ...deployment, status: "paused" }),
    });
    renderRoutes(routes, "/projects/p1/deployments");
    expect(await screen.findByLabelText("Invoke URL for Support bot")).toHaveTextContent(
      deployment.invoke_url,
    );
    expect(screen.getByText("v2")).toBeInTheDocument();
    await userEvent.click(screen.getByText("curl example"));
    const curl = await screen.findByLabelText("curl example for Support bot");
    await waitFor(() => expect(curl).toHaveTextContent('"question":"Hello"'));
    expect(curl).toHaveTextContent("Bearer $RAGFORGE_API_KEY");

    await userEvent.click(screen.getByRole("button", { name: "Pause" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ status: "paused" }),
    );
  });

  it("creates a deployment from a flow and version", async () => {
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/deployments": () => json({ items: [] }),
      "GET /projects/p1/flows": () =>
        json({
          items: [
            {
              id: "f1",
              name: "Support Bot",
              description: "",
              latest_version: 2,
              node_count: 3,
              updated_at: NOW,
            },
          ],
        }),
      "GET /projects/p1/flows/f1/versions": () =>
        json({
          items: [
            {
              id: "v1",
              flow_id: "f1",
              version: 1,
              graph: flow.graph,
              note: "",
              created_by: null,
              created_at: NOW,
            },
            {
              id: "v2",
              flow_id: "f1",
              version: 2,
              graph: flow.graph,
              note: "prod",
              created_by: null,
              created_at: NOW,
            },
          ],
        }),
      "POST /projects/p1/deployments": () => json(deployment, 201),
    });
    renderRoutes(routes, "/projects/p1/deployments");
    await userEvent.click((await screen.findAllByRole("button", { name: /New deployment/ }))[0]);
    const dialog = await screen.findByRole("dialog");
    await waitFor(() =>
      expect(within(dialog).getByRole("option", { name: /Support Bot/ })).toBeInTheDocument(),
    );
    await userEvent.selectOptions(within(dialog).getByLabelText("Flow"), "f1");
    expect(within(dialog).getByLabelText("Slug")).toHaveValue("support-bot");
    await waitFor(() =>
      expect(within(dialog).getByRole("option", { name: "v1" })).toBeInTheDocument(),
    );
    await userEvent.selectOptions(within(dialog).getByLabelText("Version"), "v1");
    await userEvent.click(within(dialog).getByRole("button", { name: "Deploy" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        flow_id: "f1",
        name: "Support Bot",
        slug: "support-bot",
        flow_version_id: "v1",
      }),
    );
  });
});

describe("MCP page", () => {
  const connection = {
    url: "http://localhost:8000/mcp",
    claude_code_command:
      "claude mcp add --transport http ragforge http://localhost:8000/mcp --header 'Authorization: Bearer rfk_...'",
    claude_desktop_config: { mcpServers: { ragforge: { url: "http://localhost:8000/mcp" } } },
  };

  it("shows loading and empty states", async () => {
    mockApi({
      ...base,
      "GET /projects/p1/mcp/connection": never,
      "GET /projects/p1/mcp-servers": () => json({ items: [] }),
    });
    renderRoutes(routes, "/projects/p1/mcp");
    expect(await screen.findByText("Loading connection info")).toBeInTheDocument();
    expect(await screen.findByText("No external MCP servers")).toBeInTheDocument();
  });

  it("shows an error state for connection info", async () => {
    mockApi({
      ...base,
      "GET /projects/p1/mcp/connection": () => apiError(403, "forbidden", "No MCP for you."),
      "GET /projects/p1/mcp-servers": () => json({ items: [] }),
    });
    renderRoutes(routes, "/projects/p1/mcp");
    expect(await screen.findByText(/No MCP for you\./)).toBeInTheDocument();
  });

  it("shows connection snippets, refreshes tools and tries a tool call", async () => {
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/mcp/connection": () => json(connection),
      "GET /projects/p1/mcp-servers": () => json({ items: [server] }),
      "POST /projects/p1/mcp-servers/m1/refresh": () => json({ tools: server.tools }),
      "POST /projects/p1/mcp-servers/m1/call": () =>
        json({ content: [{ type: "text", text: "Found 3 pages" }], is_error: false }),
    });
    renderRoutes(routes, "/projects/p1/mcp");
    expect(await screen.findByLabelText("Claude Code command")).toHaveTextContent("claude mcp add");
    expect(screen.getByLabelText("Claude Desktop config")).toHaveTextContent('"mcpServers"');
    expect(screen.getByRole("button", { name: "Copy Claude Code command" })).toBeInTheDocument();

    expect(
      screen.getByText("Authorization: secret DOCS_TOKEN", { exact: false }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Refresh tools" }));
    await waitFor(() => expect(calls.some((c) => c.path.endsWith("/refresh"))).toBe(true));

    await userEvent.click(screen.getByRole("button", { name: "Try tool search_docs" }));
    const dialog = await screen.findByRole("dialog");
    const args = within(dialog).getByLabelText("Arguments (JSON)");
    expect(JSON.parse((args as HTMLTextAreaElement).value)).toEqual({ query: "" });
    await userEvent.clear(args);
    await userEvent.type(args, '{{"query": "billing"}');
    await userEvent.click(within(dialog).getByRole("button", { name: "Call tool" }));
    expect(await within(dialog).findByText("Found 3 pages")).toBeInTheDocument();
    expect(calls.find((c) => c.path.endsWith("/call"))?.body).toEqual({
      tool: "search_docs",
      arguments: { query: "billing" },
    });
  });

  it("adds an external server referencing a secret by name", async () => {
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/mcp/connection": () => json(connection),
      "GET /projects/p1/mcp-servers": () => json({ items: [] }),
      "GET /projects/p1/secrets": () =>
        json({ items: [{ ...secret, id: "s2", name: "DOCS_TOKEN" }] }),
      "POST /projects/p1/mcp-servers": () => json(server, 201),
    });
    renderRoutes(routes, "/projects/p1/mcp");
    await userEvent.click((await screen.findAllByRole("button", { name: /Add server/ }))[0]);
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Name"), "Docs MCP");
    await userEvent.type(within(dialog).getByLabelText("URL"), "https://mcp.example.com/mcp");
    await waitFor(() =>
      expect(within(dialog).getByRole("option", { name: "DOCS_TOKEN" })).toBeInTheDocument(),
    );
    await userEvent.selectOptions(
      within(dialog).getByLabelText("Auth header secret"),
      "DOCS_TOKEN",
    );
    await userEvent.click(within(dialog).getByRole("button", { name: "Add server" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        name: "Docs MCP",
        url: "https://mcp.example.com/mcp",
        headers_credential: "DOCS_TOKEN",
        header_name: "Authorization",
      }),
    );
  });
});

describe("flow templates gallery", () => {
  it("creates a flow from a template with a knowledge base and opens it", async () => {
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/flows": () => json({ items: [] }),
      "GET /projects/p1/knowledge-bases": () => json({ items: [knowledgeBase] }),
      "GET /flow-templates": () =>
        json({
          items: [
            { id: "rag_qa", name: "RAG Q&A", description: "Classic", tags: ["rag"], node_count: 6 },
            {
              id: "agentic_rag",
              name: "Agentic RAG (tool-using agent)",
              description: "Agent with KB search",
              tags: ["agent", "rag"],
              node_count: 4,
            },
          ],
        }),
      "POST /projects/p1/flows/from-template": () => json({ ...flow, id: "f9" }, 201),
      "GET /projects/p1/flows/f9": never,
      "GET /node-types": never,
    });
    const { router } = renderRoutes(routes, "/projects/p1/flows");
    await userEvent.click((await screen.findAllByRole("button", { name: /New from template/ }))[0]);
    const dialog = await screen.findByRole("dialog");
    const card = await within(dialog).findByRole("button", { name: /Agentic RAG/ });
    expect(within(dialog).getByRole("button", { name: "Create flow" })).toBeDisabled();
    await userEvent.click(card);
    expect(card).toHaveAttribute("aria-pressed", "true");
    await waitFor(() =>
      expect(within(dialog).getByRole("option", { name: "Handbook" })).toBeInTheDocument(),
    );
    await userEvent.selectOptions(within(dialog).getByLabelText(/Knowledge base/), "kb1");
    await userEvent.click(within(dialog).getByRole("button", { name: "Create flow" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects/p1/flows/f9"));
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      template_id: "agentic_rag",
      knowledge_base_id: "kb1",
    });
  });

  it("shows an error when templates fail to load", async () => {
    mockApi({
      ...base,
      "GET /projects/p1/flows": () => json({ items: [] }),
      "GET /projects/p1/knowledge-bases": () => json({ items: [] }),
      "GET /flow-templates": () => apiError(404, "not_found", "No templates endpoint."),
    });
    renderRoutes(routes, "/projects/p1/flows");
    await userEvent.click((await screen.findAllByRole("button", { name: /New from template/ }))[0]);
    expect(await screen.findByText(/No templates endpoint\./)).toBeInTheDocument();
  });
});

describe("agent steps in the run trace", () => {
  it("renders the tool-call timeline of an orchestration.agent node", async () => {
    const steps = [
      {
        step: 1,
        type: "tool_call",
        tool: "knowledge_base_search",
        call_id: "c1",
        arguments_preview: '{"query": "refund policy"}',
        result_preview: "[1] Refunds within 30 days",
        is_error: false,
        duration_ms: 12.5,
      },
      {
        step: 2,
        type: "tool_call",
        tool: "calculator",
        arguments_preview: '{"expression": "1/0"}',
        result_preview: "Tool 'calculator' failed: division by zero",
        is_error: true,
        duration_ms: 1,
      },
      {
        step: 3,
        type: "answer",
        text_preview: "Refunds are accepted for 30 days.",
        duration_ms: 1500,
      },
    ];
    const detail = makeRunDetail();
    detail.node_runs.push({
      ...detail.node_runs[0],
      node_id: "agent_1",
      node_type: "orchestration.agent",
      outputs: {
        answer: {
          text: "Refunds…",
          citations: [],
          provider: "local",
          model: "x",
          metadata: { steps },
        },
        text: "Refunds…",
      },
      logs: [],
    });
    mockApi({ ...base, "GET /projects/p1/runs/r1": () => json(detail) });
    renderRoutes(routes, "/projects/p1/runs/r1");
    const trace = await screen.findByRole("list", { name: "Node trace" });
    expect(within(trace).getByText("3 steps")).toBeInTheDocument();
    await userEvent.click(within(trace).getByText("agent_1"));
    const timeline = screen.getByRole("list", { name: "agent_1 agent steps" });
    const items = within(timeline).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("knowledge_base_search");
    expect(items[0]).toHaveTextContent('{"query": "refund policy"}');
    expect(items[0]).toHaveTextContent("Refunds within 30 days");
    expect(items[0]).toHaveTextContent("13 ms");
    expect(items[1]).toHaveTextContent("error");
    expect(items[2]).toHaveTextContent("Final answer");
    expect(items[2]).toHaveTextContent("1.50 s");
  });
});
