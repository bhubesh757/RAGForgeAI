/**
 * Conversion between the persisted `FlowGraph` (execution semantics + layout)
 * and React Flow's editor nodes/edges. Round-tripping must be lossless for
 * every field the backend schema defines.
 */

import type { Viewport } from "@xyflow/react";

import { FLOW_SCHEMA_VERSION } from "@/config/constants";
import { EDITOR_NODE_KIND, type EditorEdge, type EditorNode } from "@/features/flow-builder/types";
import type { FlowGraph } from "@/types/api";

/** Build a deterministic edge ID from its endpoints. */
export function edgeId(
  source: string,
  sourcePort: string,
  target: string,
  targetPort: string,
): string {
  return `${source}:${sourcePort}->${target}:${targetPort}`;
}

/** Saved graph → editor state. */
export function graphToEditor(graph: FlowGraph): {
  nodes: EditorNode[];
  edges: EditorEdge[];
  viewport: Viewport | null;
} {
  const nodes: EditorNode[] = graph.nodes.map((node) => ({
    id: node.id,
    type: EDITOR_NODE_KIND,
    position: { x: node.position.x, y: node.position.y },
    data: {
      nodeType: node.type,
      label: node.label ?? "",
      config: { ...node.config },
      ui: { ...(node.ui ?? {}) },
    },
  }));
  const edges: EditorEdge[] = graph.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    sourceHandle: edge.source_port,
    target: edge.target,
    targetHandle: edge.target_port,
  }));
  const { x, y, zoom } = graph.viewport;
  const viewport =
    typeof x === "number" && typeof y === "number" && typeof zoom === "number"
      ? { x, y, zoom }
      : null;
  return { nodes, edges, viewport };
}

/** Editor state → graph payload for save/validate/export. */
export function editorToGraph(
  nodes: EditorNode[],
  edges: EditorEdge[],
  viewport: Viewport | null,
): FlowGraph {
  return {
    schema_version: FLOW_SCHEMA_VERSION,
    nodes: nodes.map((node) => ({
      id: node.id,
      type: node.data.nodeType,
      config: node.data.config,
      label: node.data.label.trim() === "" ? null : node.data.label,
      position: { x: node.position.x, y: node.position.y },
      ui: node.data.ui,
    })),
    edges: edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      source_port: edge.sourceHandle ?? "",
      target: edge.target,
      target_port: edge.targetHandle ?? "",
    })),
    viewport: viewport ? { x: viewport.x, y: viewport.y, zoom: viewport.zoom } : {},
  };
}
