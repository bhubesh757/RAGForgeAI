import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { NodeConfigPanel } from "@/features/flow-builder/NodeConfigPanel";
import { NodePalette } from "@/features/flow-builder/NodePalette";
import type { EditorNode } from "@/features/flow-builder/types";
import { knowledgeBase, nodeDefinitions } from "@/test/fixtures";
import type { NodeDefinition } from "@/types/api";

describe("NodePalette", () => {
  it("groups nodes by category, filters by search and adds via keyboard-accessible button", async () => {
    const onAdd = vi.fn();
    render(<NodePalette definitions={nodeDefinitions} onAdd={onAdd} />);
    expect(screen.getByRole("region", { name: "Input / Output" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Retrieval" })).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Search nodes"), "vector");
    expect(screen.queryByText("Input")).not.toBeInTheDocument();
    screen.getByRole("button", { name: "Add Retriever" }).focus();
    await userEvent.keyboard("{Enter}");
    expect(onAdd).toHaveBeenCalledWith(nodeDefinitions[2]);

    await userEvent.clear(screen.getByLabelText("Search nodes"));
    await userEvent.type(screen.getByLabelText("Search nodes"), "zzz");
    expect(screen.getByText(/No nodes match/)).toBeInTheDocument();
  });
});

const kbDefinition: NodeDefinition = {
  ...nodeDefinitions[0],
  type: "rag.knowledge_base",
  display_name: "Knowledge Base",
  category: "knowledge",
  config_schema: {
    type: "object",
    properties: { knowledge_base_id: { type: "string", title: "Knowledge Base", format: "uuid" } },
    required: ["knowledge_base_id"],
  },
};

function node(nodeType: string, config: Record<string, unknown>): EditorNode {
  return {
    id: "n1",
    type: "flowNode",
    position: { x: 0, y: 0 },
    data: { nodeType, label: "", config, ui: {} },
  };
}

describe("NodeConfigPanel", () => {
  it("validates config against the schema and reports changes", async () => {
    const onConfigChange = vi.fn();
    render(
      <NodeConfigPanel
        node={node("rag.retriever", { top_k: 500 })}
        definition={nodeDefinitions[2]}
        issues={[
          {
            code: "missing_input",
            message: "Query is not connected.",
            severity: "error",
            node_id: "n1",
            edge_id: null,
            field: null,
          },
        ]}
        options={{ knowledgeBases: [], llmProviders: [] }}
        onConfigChange={onConfigChange}
        onLabelChange={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(screen.getByText("Top K must be ≤ 50.")).toBeInTheDocument();
    expect(screen.getByText("Query is not connected.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Score Threshold"), "5");
    expect(onConfigChange).toHaveBeenLastCalledWith("score_threshold", 5);
  });

  it("offers a knowledge base picker backed by real data", async () => {
    const onConfigChange = vi.fn();
    render(
      <NodeConfigPanel
        node={node("rag.knowledge_base", {})}
        definition={kbDefinition}
        issues={[]}
        options={{ knowledgeBases: [knowledgeBase], llmProviders: [] }}
        onConfigChange={onConfigChange}
        onLabelChange={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(screen.getByText("Knowledge Base is required.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Knowledge Base *"), "Handbook");
    expect(onConfigChange).toHaveBeenCalledWith("knowledge_base_id", "kb1");
  });

  it("never renders inputs for secret config fields", () => {
    render(
      <NodeConfigPanel
        node={node("core.input", {})}
        definition={{ ...nodeDefinitions[0], secret_config_fields: ["name"] }}
        issues={[]}
        options={{ knowledgeBases: [], llmProviders: [] }}
        onConfigChange={vi.fn()}
        onLabelChange={vi.fn()}
        onRemove={vi.fn()}
      />,
    );
    expect(screen.getByText(/Secret field: configure it on the server/)).toBeInTheDocument();
  });
});
