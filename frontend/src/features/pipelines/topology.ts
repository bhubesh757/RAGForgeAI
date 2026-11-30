/** Pure conversion of a compiled LangGraph topology into React Flow nodes and edges. */

import { MarkerType, type Edge, type Node } from "@xyflow/react";

import {
  initialRunState,
  nodeState,
  type NodeRunState,
  type RunState,
} from "@/features/pipelines/runState";
import type { PipelineTopology, TopologyEdge, TopologyNode } from "@/types/pipelines";

export const COLUMN_GAP = 250;
export const ROW_GAP = 130;
/** Terminal pills are shorter than stage cards; nudge them so their centres line up. */
export const TERMINAL_OFFSET_Y = 26;

export const STAGE_NODE = "pipelineStage";
export const TERMINAL_NODE = "pipelineTerminal";

/** Handles used by the rewrite loop back-edges. */
export const LOOP_SOURCE_HANDLE = "loop-out";
export const LOOP_TARGET_HANDLE = "loop-in";

export interface PipelineNodeData extends Record<string, unknown> {
  topology: TopologyNode;
  run: NodeRunState;
  selected: boolean;
}

export type PipelineFlowNode = Node<PipelineNodeData>;

/** Edges going back into retrieval from the query rewriter (the corrective loop). */
export function isLoopBackEdge(edge: TopologyEdge): boolean {
  return edge.source === "rewrite_query";
}

export function nodePosition(
  topology: PipelineTopology,
  node: TopologyNode,
): { x: number; y: number } {
  const cell = topology.layout[node.id] ?? { column: 0, row: 0 };
  const y = cell.row * ROW_GAP + (node.kind === "terminal" ? TERMINAL_OFFSET_Y : 0);
  return { x: cell.column * COLUMN_GAP, y };
}

const EDGE_STROKE = "var(--muted-foreground)";
const ACTIVE_STROKE = "var(--primary)";
const DONE_STROKE = "var(--success)";

function edgeStroke(run: RunState | null, edge: TopologyEdge): string {
  if (!run) return EDGE_STROKE;
  const target = nodeState(run, edge.target).status;
  const source = nodeState(run, edge.source).status;
  if (target === "running" && source === "done") return ACTIVE_STROKE;
  if (target === "done" && source === "done") return DONE_STROKE;
  return EDGE_STROKE;
}

/** Build the React Flow edge for a topology edge. */
export function toFlowEdge(edge: TopologyEdge, run: RunState | null = null): Edge {
  const loop = isLoopBackEdge(edge);
  const stroke = edgeStroke(run, edge);
  const targetRunning = run ? nodeState(run, edge.target).status === "running" : false;
  return {
    id: `${edge.source}->${edge.target}`,
    source: edge.source,
    target: edge.target,
    ...(loop ? { sourceHandle: LOOP_SOURCE_HANDLE, targetHandle: LOOP_TARGET_HANDLE } : {}),
    type: loop ? "smoothstep" : "default",
    animated: loop || targetRunning,
    label: edge.label ?? undefined,
    markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
    style: {
      stroke,
      strokeWidth: 1.5,
      ...(edge.conditional ? { strokeDasharray: "6 4" } : {}),
    },
    labelStyle: { fill: "var(--foreground)", fontSize: 11, fontWeight: 500 },
    labelBgStyle: { fill: "var(--surface)" },
    labelBgPadding: [4, 2],
    labelBgBorderRadius: 4,
    data: { conditional: edge.conditional, loop },
  };
}

/** Topology + live run state → positioned React Flow elements. */
export function toFlowElements(
  topology: PipelineTopology,
  run: RunState | null = null,
  selectedId: string | null = null,
): { nodes: PipelineFlowNode[]; edges: Edge[] } {
  const nodes = topology.nodes.map<PipelineFlowNode>((node) => ({
    id: node.id,
    type: node.kind === "terminal" ? TERMINAL_NODE : STAGE_NODE,
    position: nodePosition(topology, node),
    data: {
      topology: node,
      run: nodeState(run ?? initialRunState, node.id),
      selected: node.id === selectedId,
    },
    draggable: false,
    connectable: false,
    selectable: node.kind !== "terminal",
  }));
  const edges = topology.edges.map((edge) => toFlowEdge(edge, run));
  return { nodes, edges };
}
