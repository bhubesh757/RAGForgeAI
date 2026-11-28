/**
 * Export/import of flow definitions as JSON files. Imports are structurally
 * checked here; semantic validation happens on the server.
 */

import { FLOW_SCHEMA_VERSION } from "@/config/constants";
import type { FlowEdge, FlowGraph, FlowNode } from "@/types/api";

export class FlowImportError extends Error {}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseNode(value: unknown, index: number): FlowNode {
  if (!isRecord(value) || typeof value.id !== "string" || typeof value.type !== "string") {
    throw new FlowImportError(`Node #${index + 1} must have string "id" and "type".`);
  }
  const position = isRecord(value.position) ? value.position : {};
  return {
    id: value.id,
    type: value.type,
    config: isRecord(value.config) ? value.config : {},
    label: typeof value.label === "string" ? value.label : null,
    position: {
      x: typeof position.x === "number" ? position.x : 0,
      y: typeof position.y === "number" ? position.y : 0,
    },
    ui: isRecord(value.ui) ? value.ui : {},
  };
}

function parseEdge(value: unknown, index: number): FlowEdge {
  const keys = ["id", "source", "source_port", "target", "target_port"] as const;
  if (!isRecord(value) || keys.some((key) => typeof value[key] !== "string")) {
    throw new FlowImportError(`Edge #${index + 1} must have string ${keys.join(", ")}.`);
  }
  return {
    id: value.id as string,
    source: value.source as string,
    source_port: value.source_port as string,
    target: value.target as string,
    target_port: value.target_port as string,
  };
}

/** Parse an exported flow file (either a bare graph or `{ graph }`). */
export function parseFlowFile(text: string): FlowGraph {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw new FlowImportError("The file is not valid JSON.");
  }
  const graph = isRecord(data) && isRecord(data.graph) ? data.graph : data;
  if (!isRecord(graph) || !Array.isArray(graph.nodes) || !Array.isArray(graph.edges)) {
    throw new FlowImportError('Expected a flow graph with "nodes" and "edges" arrays.');
  }
  if (graph.schema_version !== undefined && graph.schema_version !== FLOW_SCHEMA_VERSION) {
    throw new FlowImportError(`Unsupported flow schema version ${String(graph.schema_version)}.`);
  }
  const nodes = graph.nodes.map(parseNode);
  const ids = new Set<string>();
  for (const node of nodes) {
    if (ids.has(node.id)) throw new FlowImportError(`Duplicate node id "${node.id}".`);
    ids.add(node.id);
  }
  const edges = graph.edges.map(parseEdge);
  for (const edge of edges) {
    if (!ids.has(edge.source) || !ids.has(edge.target)) {
      throw new FlowImportError(`Edge "${edge.id}" references a missing node.`);
    }
  }
  const viewport: Record<string, number> = {};
  if (isRecord(graph.viewport)) {
    for (const [key, value] of Object.entries(graph.viewport)) {
      if (typeof value === "number") viewport[key] = value;
    }
  }
  return { schema_version: FLOW_SCHEMA_VERSION, nodes, edges, viewport };
}

/** Serialize a flow for download. */
export function serializeFlowFile(name: string, graph: FlowGraph): string {
  return JSON.stringify({ name, graph }, null, 2);
}
