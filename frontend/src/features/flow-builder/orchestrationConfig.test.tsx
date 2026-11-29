import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { NodeConfigPanel } from "@/features/flow-builder/NodeConfigPanel";
import { NodePalette } from "@/features/flow-builder/NodePalette";
import type { EditorNode } from "@/features/flow-builder/types";
import { INITIAL_PLAYGROUND_FORM, toPlaygroundConfig } from "@/features/playground/configForm";
import { PlaygroundConfigPanel } from "@/features/playground/PlaygroundConfigPanel";
import { knowledgeBase, nodeDefinitions } from "@/test/fixtures";
import { renderWithProviders } from "@/test/utils";
import type { McpServer, NodeDefinition, ProjectLlmProvider, Secret } from "@/types/api";

const NOW = "2026-11-29T12:00:00Z";

const agentDefinition: NodeDefinition = {
  ...nodeDefinitions[0],
  type: "orchestration.agent",
  display_name: "Agent",
  category: "orchestration",
  config_schema: {
    type: "object",
    $defs: {
      BuiltinTool: {
        type: "string",
        enum: ["knowledge_base_search", "calculator", "current_time"],
      },
    },
    properties: {
      provider: { type: "string", title: "Provider" },
      credential: { anyOf: [{ type: "string" }, { type: "null" }], title: "Credential" },
      knowledge_base_ids: {
        type: "array",
        items: { type: "string", format: "uuid" },
        title: "Knowledge bases",
        default: [],
      },
      builtin_tools: {
        type: "array",
        items: { $ref: "#/$defs/BuiltinTool" },
        title: "Built-in tools",
        default: [],
      },
      mcp_server_ids: {
        type: "array",
        items: { type: "string", format: "uuid" },
        title: "MCP servers",
        default: [],
      },
    },
  },
};

const mcpToolDefinition: NodeDefinition = {
  ...nodeDefinitions[0],
  type: "tools.mcp_tool",
  display_name: "MCP Tool",
  category: "tools",
  config_schema: {
    type: "object",
    properties: {
      server_id: { type: "string", title: "Server" },
      tool: { type: "string", title: "Tool" },
    },
  },
};

const secrets: Secret[] = [
  {
    id: "s1",
    name: "MY_GEMINI",
    description: "",
    preview: "",
    created_at: NOW,
    updated_at: NOW,
    last_used_at: null,
  },
];

const mcpServers: McpServer[] = [
  {
    id: "m1",
    name: "Docs MCP",
    url: "https://mcp.example.com",
    header_name: "Authorization",
    headers_credential: null,
    enabled: true,
    tools: [{ name: "search_docs", description: "", input_schema: { type: "object" } }],
    last_refreshed_at: NOW,
    created_at: NOW,
  },
];

const gemini: ProjectLlmProvider = {
  id: "gemini",
  display_name: "Google Gemini",
  models: ["gemini-2.5-flash"],
  default_model: "gemini-2.5-flash",
  configured: false,
  local_demo: false,
  credential_source: null,
};

function node(nodeType: string, config: Record<string, unknown>): EditorNode {
  return {
    id: "n1",
    type: "flowNode",
    position: { x: 0, y: 0 },
    data: { nodeType, label: "", config, ui: {} },
  };
}

describe("palette categories", () => {
  it("groups orchestration and tools nodes", () => {
    renderWithProviders(
      <NodePalette definitions={[agentDefinition, mcpToolDefinition]} onAdd={vi.fn()} />,
    );
    expect(screen.getByRole("region", { name: "Orchestration" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Tools" })).toBeInTheDocument();
  });
});

describe("agent config pickers", () => {
  it("offers secret names for credential and checkbox pickers for KB, tool and MCP lists", async () => {
    const onConfigChange = vi.fn();
    renderWithProviders(
      <NodeConfigPanel
        node={node("orchestration.agent", {
          provider: "gemini",
          knowledge_base_ids: [],
          builtin_tools: ["calculator"],
          mcp_server_ids: [],
        })}
        definition={agentDefinition}
        issues={[]}
        options={{
          knowledgeBases: [knowledgeBase],
          llmProviders: [gemini],
          secrets,
          mcpServers,
        }}
        onConfigChange={onConfigChange}
        onLabelChange={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(screen.getByTestId("credential-status")).toHaveTextContent("Not configured");
    expect(screen.getByRole("link", { name: "Add a key…" })).toHaveAttribute(
      "href",
      "/account/api-keys",
    );
    await userEvent.selectOptions(screen.getByLabelText("Credential"), "MY_GEMINI");
    expect(onConfigChange).toHaveBeenCalledWith("credential", "MY_GEMINI");

    const kbs = screen.getByRole("group", { name: "Knowledge bases" });
    await userEvent.click(within(kbs).getByLabelText("Handbook"));
    expect(onConfigChange).toHaveBeenCalledWith("knowledge_base_ids", ["kb1"]);

    const tools = screen.getByRole("group", { name: "Built-in tools" });
    expect(within(tools).getByLabelText("calculator")).toBeChecked();
    await userEvent.click(within(tools).getByLabelText("current_time"));
    expect(onConfigChange).toHaveBeenCalledWith("builtin_tools", ["calculator", "current_time"]);

    const servers = screen.getByRole("group", { name: "MCP servers" });
    await userEvent.click(within(servers).getByLabelText("Docs MCP (1 tools)"));
    expect(onConfigChange).toHaveBeenCalledWith("mcp_server_ids", ["m1"]);
  });

  it("picks the MCP tool node's server and tool from the registry", async () => {
    const onConfigChange = vi.fn();
    renderWithProviders(
      <NodeConfigPanel
        node={node("tools.mcp_tool", { server_id: "m1" })}
        definition={mcpToolDefinition}
        issues={[]}
        options={{ knowledgeBases: [], llmProviders: [], mcpServers }}
        onConfigChange={onConfigChange}
        onLabelChange={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Server")).toHaveValue("m1");
    await userEvent.selectOptions(screen.getByLabelText("Tool"), "search_docs");
    expect(onConfigChange).toHaveBeenCalledWith("tool", "search_docs");
  });
});

describe("key picker", () => {
  const personal = {
    id: "0b6f2d2e-1c1a-4c55-9a43-7d1f1f6f0a01",
    label: "Personal",
    preview: "••••wxyz",
    is_default: false,
  };

  function renderPanel(provider: ProjectLlmProvider, credential = "") {
    const onChange = vi.fn();
    renderWithProviders(
      <PlaygroundConfigPanel
        form={{ ...INITIAL_PLAYGROUND_FORM, llmProvider: provider.id, credential }}
        onChange={onChange}
        knowledgeBases={[]}
        llmProviders={[provider]}
        secrets={secrets}
      />,
    );
    return onChange;
  }

  it("offers built-in Gemini, then personal keys, then project secrets", async () => {
    const onChange = renderPanel({
      ...gemini,
      configured: true,
      builtin: true,
      credential_source: "server",
      personal_keys: [personal],
    });
    const picker = screen.getByLabelText("API key");
    const options = within(picker)
      .getAllByRole("option")
      .map((o) => o.textContent);
    expect(options).toEqual(["Built-in (RAGForge Gemini)", "Personal (••••wxyz)", "MY_GEMINI"]);
    expect(within(picker).getByRole("group", { name: "My API keys" })).toBeInTheDocument();
    expect(within(picker).getByRole("group", { name: "Project secrets" })).toBeInTheDocument();
    expect(screen.getByTestId("credential-status")).toHaveTextContent(
      "Key: Built-in (RAGForge Gemini)",
    );
    expect(screen.getByRole("link", { name: "Add a key…" })).toHaveAttribute(
      "href",
      "/account/api-keys",
    );
    await userEvent.selectOptions(picker, personal.id);
    expect(onChange).toHaveBeenCalledWith({ credential: personal.id });
  });

  it.each([
    [
      {
        ...gemini,
        configured: true,
        credential_source: "personal_key" as const,
        personal_keys: [{ ...personal, is_default: true }],
      },
      "your default key “Personal”",
    ],
    [
      { ...gemini, configured: true, credential_source: "project_secret" as const },
      "project secret",
    ],
    [gemini, "Not configured"],
  ])("shows where the key comes from (%#)", (provider, text) => {
    renderPanel(provider);
    expect(screen.getByTestId("credential-status")).toHaveTextContent(text);
  });

  it("names an explicitly chosen key and sends its id in the config", () => {
    renderPanel({ ...gemini, personal_keys: [personal] }, personal.id);
    expect(screen.getByTestId("credential-status")).toHaveTextContent("Using your key “Personal”");
    const result = toPlaygroundConfig({
      ...INITIAL_PLAYGROUND_FORM,
      llmProvider: "gemini",
      credential: personal.id,
    });
    expect(result.ok && result.config.credential).toBe(personal.id);
  });
});
