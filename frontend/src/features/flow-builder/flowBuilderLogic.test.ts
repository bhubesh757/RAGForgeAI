import { describe, expect, it } from "vitest";

import {
  defaultConfig,
  fieldsFromSchema,
  validateConfig,
} from "@/features/flow-builder/configSchema";
import { connectionError, isPortCompatible } from "@/features/flow-builder/connectionRules";
import {
  FlowImportError,
  parseFlowFile,
  serializeFlowFile,
} from "@/features/flow-builder/flowFile";
import { editorToGraph, graphToEditor } from "@/features/flow-builder/graphConversion";
import { clientConfigIssues, issuesFromError } from "@/features/flow-builder/issues";
import { ApiError } from "@/services/http";
import { nodeDefinitions } from "@/test/fixtures";
import type { FlowGraph, JsonSchema } from "@/types/api";

const definitions = new Map(nodeDefinitions.map((d) => [d.type, d]));

const graph: FlowGraph = {
  schema_version: 1,
  nodes: [
    {
      id: "input_1",
      type: "core.input",
      config: { name: "question" },
      label: "Question",
      position: { x: 1, y: 2 },
      ui: { color: "blue" },
    },
    {
      id: "retriever_1",
      type: "rag.retriever",
      config: { top_k: 5 },
      label: null,
      position: { x: 300, y: 0 },
      ui: {},
    },
    {
      id: "output_1",
      type: "core.output",
      config: { name: "out" },
      label: null,
      position: { x: 600, y: 0 },
      ui: {},
    },
  ],
  edges: [
    {
      id: "e1",
      source: "input_1",
      source_port: "text",
      target: "retriever_1",
      target_port: "query",
    },
  ],
  viewport: { x: 10, y: 20, zoom: 1.5 },
};

describe("graph conversion", () => {
  it("round-trips every schema field losslessly", () => {
    const { nodes, edges, viewport } = graphToEditor(graph);
    expect(viewport).toEqual({ x: 10, y: 20, zoom: 1.5 });
    expect(editorToGraph(nodes, edges, viewport)).toEqual(graph);
  });

  it("treats an empty viewport as unset", () => {
    expect(graphToEditor({ ...graph, viewport: {} }).viewport).toBeNull();
  });
});

describe("connection rules", () => {
  const { nodes, edges } = graphToEditor(graph);

  it("accepts same-type and any-type targets only", () => {
    expect(isPortCompatible("text", "text")).toBe(true);
    expect(isPortCompatible("retrieval", "any")).toBe(true);
    expect(isPortCompatible("text", "retrieval")).toBe(false);
  });

  it("allows a compatible connection", () => {
    expect(
      connectionError(
        {
          source: "retriever_1",
          sourceHandle: "retrieval",
          target: "output_1",
          targetHandle: "value",
        },
        nodes,
        edges,
        definitions,
      ),
    ).toBeNull();
  });

  it("rejects type mismatches with an actionable message", () => {
    expect(
      connectionError(
        {
          source: "input_1",
          sourceHandle: "text",
          target: "retriever_1",
          targetHandle: "knowledge_base",
        },
        nodes,
        edges,
        definitions,
      ),
    ).toMatch(/Type mismatch/);
  });

  it("rejects a second edge into an occupied input port", () => {
    const withSecondInput = [...nodes, { ...nodes[0], id: "input_2" }];
    expect(
      connectionError(
        { source: "input_2", sourceHandle: "text", target: "retriever_1", targetHandle: "query" },
        withSecondInput,
        edges,
        definitions,
      ),
    ).toMatch(/already has a connection/);
  });

  it("rejects self-loops and cycles", () => {
    expect(
      connectionError(
        { source: "output_1", sourceHandle: "x", target: "output_1", targetHandle: "value" },
        nodes,
        edges,
        definitions,
      ),
    ).toMatch(/itself/);
    const loopDefs = new Map(definitions);
    loopDefs.set("core.output", {
      ...definitions.get("core.output")!,
      outputs: [{ name: "text", type: "text", label: "Text", required: true, description: "" }],
    });
    const cyclic = [
      ...edges,
      {
        id: "e2",
        source: "retriever_1",
        sourceHandle: "retrieval",
        target: "output_1",
        targetHandle: "value",
      },
    ];
    expect(
      connectionError(
        { source: "output_1", sourceHandle: "text", target: "input_1", targetHandle: "text" },
        nodes,
        cyclic,
        loopDefs,
      ),
    ).toBe("Unknown port.");
    const loopInputDefs = new Map(loopDefs);
    loopInputDefs.set("core.input", {
      ...definitions.get("core.input")!,
      inputs: [{ name: "text", type: "text", label: "Text", required: false, description: "" }],
    });
    expect(
      connectionError(
        { source: "output_1", sourceHandle: "text", target: "input_1", targetHandle: "text" },
        nodes,
        cyclic,
        loopInputDefs,
      ),
    ).toMatch(/cycle/);
  });
});

describe("config schema", () => {
  const schema: JsonSchema = {
    type: "object",
    properties: {
      top_k: { type: "integer", title: "Top K", default: 5, minimum: 1, maximum: 50 },
      mode: { $ref: "#/$defs/Mode", default: "refuse" },
      system_prompt: { type: "string", title: "System Prompt" },
      model: { anyOf: [{ type: "string" }, { type: "null" }], default: null, title: "Model" },
      metadata_filter: { type: "object", title: "Metadata Filter", default: {} },
      name: { type: "string", title: "Name", minLength: 1 },
    },
    required: ["name"],
    $defs: { Mode: { type: "string", enum: ["refuse", "answer_anyway"], title: "Mode" } },
  };

  it("maps pydantic schema shapes to field kinds", () => {
    const fields = Object.fromEntries(fieldsFromSchema(schema).map((f) => [f.name, f]));
    expect(fields.top_k.kind).toBe("integer");
    expect(fields.mode).toMatchObject({ kind: "enum", enumValues: ["refuse", "answer_anyway"] });
    expect(fields.system_prompt.kind).toBe("text");
    expect(fields.model).toMatchObject({ kind: "string", nullable: true });
    expect(fields.metadata_filter.kind).toBe("json");
    expect(fields.name.required).toBe(true);
  });

  it("produces defaults and validates values", () => {
    expect(defaultConfig(schema)).toEqual({
      top_k: 5,
      mode: "refuse",
      model: null,
      metadata_filter: {},
    });
    expect(validateConfig(schema, { top_k: 0, name: "" })).toEqual({
      top_k: "Top K must be ≥ 1.",
      name: "Name is required.",
    });
    expect(validateConfig(schema, { top_k: 2.5, name: "q" })).toEqual({
      top_k: "Top K must be a whole number.",
    });
    expect(validateConfig(schema, { top_k: 3, name: "q", mode: "bogus" })).toEqual({
      mode: "Mode has an invalid value.",
    });
    expect(validateConfig(schema, { top_k: 3, name: "q" })).toEqual({});
  });
});

describe("validation issues", () => {
  it("reports client config issues and unknown node types", () => {
    const { nodes } = graphToEditor({
      ...graph,
      nodes: [
        { ...graph.nodes[0], config: {} },
        { ...graph.nodes[0], id: "x", type: "core.nope" },
      ],
    });
    const issues = clientConfigIssues(nodes, definitions);
    expect(issues.map((i) => [i.node_id, i.code, i.field])).toEqual([
      ["input_1", "invalid_config", "name"],
      ["x", "unknown_node_type", null],
    ]);
  });

  it("extracts issues from a 422 run rejection", () => {
    const error = new ApiError({
      status: 422,
      code: "validation_failed",
      message: "Invalid",
      details: {
        issues: [
          {
            code: "missing_input",
            message: "Query not connected",
            node_id: "retriever_1",
            severity: "error",
          },
        ],
      },
    });
    expect(issuesFromError(error)).toEqual([
      {
        code: "missing_input",
        message: "Query not connected",
        severity: "error",
        node_id: "retriever_1",
        edge_id: null,
        field: null,
      },
    ]);
    expect(issuesFromError(new ApiError({ status: 500, code: "x", message: "y" }))).toBeNull();
  });
});

describe("flow files", () => {
  it("round-trips export/import", () => {
    expect(parseFlowFile(serializeFlowFile("My flow", graph))).toEqual(graph);
  });

  it.each([
    ["not json", "{", /not valid JSON/],
    ["missing arrays", "{}", /nodes/],
    ["bad version", JSON.stringify({ schema_version: 2, nodes: [], edges: [] }), /Unsupported/],
    [
      "duplicate ids",
      JSON.stringify({
        nodes: [
          { id: "a", type: "t" },
          { id: "a", type: "t" },
        ],
        edges: [],
      }),
      /Duplicate/,
    ],
    [
      "dangling edge",
      JSON.stringify({
        nodes: [{ id: "a", type: "t" }],
        edges: [{ id: "e", source: "a", source_port: "o", target: "b", target_port: "i" }],
      }),
      /missing node/,
    ],
  ])("rejects %s", (_, text, message) => {
    expect(() => parseFlowFile(text)).toThrow(FlowImportError);
    expect(() => parseFlowFile(text)).toThrow(message);
  });
});
