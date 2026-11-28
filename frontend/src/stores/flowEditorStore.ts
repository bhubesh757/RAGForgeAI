/**
 * Working copy of the flow being edited: nodes, edges, selection, dirty flag,
 * validation issues, and undo/redo history. Persistence lives in hooks.
 */

import {
  applyEdgeChanges,
  applyNodeChanges,
  type EdgeChange,
  type NodeChange,
  type Viewport,
  type XYPosition,
} from "@xyflow/react";
import { create } from "zustand";

import { MAX_UNDO_HISTORY } from "@/config/constants";
import { edgeId, graphToEditor } from "@/features/flow-builder/graphConversion";
import { EDITOR_NODE_KIND, type EditorEdge, type EditorNode } from "@/features/flow-builder/types";
import type { FlowGraph, JsonObject, NodeDefinition, ValidationIssue } from "@/types/api";

interface Snapshot {
  nodes: EditorNode[];
  edges: EditorEdge[];
}

interface FlowEditorState {
  nodes: EditorNode[];
  edges: EditorEdge[];
  viewport: Viewport | null;
  selectedNodeId: string | null;
  dirty: boolean;
  issues: ValidationIssue[];
  past: Snapshot[];
  future: Snapshot[];
  /** Key of the last history entry, used to coalesce rapid edits (typing). */
  lastHistoryKey: string | null;
  dragging: boolean;

  load: (graph: FlowGraph) => void;
  onNodesChange: (changes: NodeChange<EditorNode>[]) => void;
  onEdgesChange: (changes: EdgeChange<EditorEdge>[]) => void;
  connect: (source: string, sourcePort: string, target: string, targetPort: string) => void;
  addNode: (definition: NodeDefinition, position: XYPosition, config: JsonObject) => string;
  updateConfig: (nodeId: string, field: string, value: unknown) => void;
  updateLabel: (nodeId: string, label: string) => void;
  removeNode: (nodeId: string) => void;
  select: (nodeId: string | null) => void;
  setViewport: (viewport: Viewport) => void;
  setIssues: (issues: ValidationIssue[]) => void;
  markSaved: () => void;
  markDirty: () => void;
  undo: () => void;
  redo: () => void;
}

/** Generate a node ID unique within `nodes`, derived from the type (e.g. `retriever_2`). */
export function nextNodeId(nodeType: string, nodes: EditorNode[]): string {
  const base = (nodeType.split(".").pop() ?? "node").replace(/[^A-Za-z0-9_-]/g, "_");
  const used = new Set(nodes.map((n) => n.id));
  let index = 1;
  while (used.has(`${base}_${index}`)) index += 1;
  return `${base}_${index}`;
}

const initialState = {
  nodes: [] as EditorNode[],
  edges: [] as EditorEdge[],
  viewport: null,
  selectedNodeId: null,
  dirty: false,
  issues: [] as ValidationIssue[],
  past: [] as Snapshot[],
  future: [] as Snapshot[],
  lastHistoryKey: null,
  dragging: false,
};

export const useFlowEditorStore = create<FlowEditorState>((set, get) => {
  /** Record the current graph before a mutation. Same `key` twice in a row coalesces. */
  const record = (key: string | null = null) => {
    const { nodes, edges, past, lastHistoryKey } = get();
    if (key !== null && key === lastHistoryKey) return;
    set({
      past: [...past, { nodes, edges }].slice(-MAX_UNDO_HISTORY),
      future: [],
      lastHistoryKey: key,
    });
  };

  const patchNodeData = (nodeId: string, patch: (node: EditorNode) => EditorNode) =>
    set((state) => ({
      nodes: state.nodes.map((node) => (node.id === nodeId ? patch(node) : node)),
      dirty: true,
    }));

  return {
    ...initialState,

    load: (graph) => {
      const { nodes, edges, viewport } = graphToEditor(graph);
      set({ ...initialState, nodes, edges, viewport });
    },

    onNodesChange: (changes) => {
      const structural = changes.some((c) => c.type === "remove" || c.type === "add");
      const dragStart = changes.some(
        (c) => c.type === "position" && c.dragging === true && !get().dragging,
      );
      const dragEnd = changes.some((c) => c.type === "position" && c.dragging === false);
      if (structural || dragStart) record();
      const meaningful = changes.some((c) => c.type !== "select" && c.type !== "dimensions");
      set((state) => {
        const nodes = applyNodeChanges(changes, state.nodes);
        const removed = changes.filter((c) => c.type === "remove").map((c) => c.id);
        return {
          nodes,
          edges: removed.length
            ? state.edges.filter((e) => !removed.includes(e.source) && !removed.includes(e.target))
            : state.edges,
          selectedNodeId:
            state.selectedNodeId && removed.includes(state.selectedNodeId)
              ? null
              : state.selectedNodeId,
          dirty: state.dirty || meaningful,
          dragging: dragStart ? true : dragEnd ? false : state.dragging,
        };
      });
    },

    onEdgesChange: (changes) => {
      if (changes.some((c) => c.type === "remove")) record();
      const meaningful = changes.some((c) => c.type !== "select");
      set((state) => ({
        edges: applyEdgeChanges(changes, state.edges),
        dirty: state.dirty || meaningful,
      }));
    },

    connect: (source, sourcePort, target, targetPort) => {
      record();
      set((state) => ({
        edges: [
          ...state.edges,
          {
            id: edgeId(source, sourcePort, target, targetPort),
            source,
            sourceHandle: sourcePort,
            target,
            targetHandle: targetPort,
          },
        ],
        dirty: true,
      }));
    },

    addNode: (definition, position, config) => {
      record();
      const id = nextNodeId(definition.type, get().nodes);
      const node: EditorNode = {
        id,
        type: EDITOR_NODE_KIND,
        position,
        data: { nodeType: definition.type, label: "", config, ui: {} },
      };
      set((state) => ({ nodes: [...state.nodes, node], selectedNodeId: id, dirty: true }));
      return id;
    },

    updateConfig: (nodeId, field, value) => {
      record(`config:${nodeId}:${field}`);
      patchNodeData(nodeId, (node) => {
        const config = { ...node.data.config };
        if (value === undefined) delete config[field];
        else config[field] = value;
        return { ...node, data: { ...node.data, config } };
      });
    },

    updateLabel: (nodeId, label) => {
      record(`label:${nodeId}`);
      patchNodeData(nodeId, (node) => ({ ...node, data: { ...node.data, label } }));
    },

    removeNode: (nodeId) => {
      record();
      set((state) => ({
        nodes: state.nodes.filter((n) => n.id !== nodeId),
        edges: state.edges.filter((e) => e.source !== nodeId && e.target !== nodeId),
        selectedNodeId: state.selectedNodeId === nodeId ? null : state.selectedNodeId,
        dirty: true,
      }));
    },

    select: (nodeId) => set({ selectedNodeId: nodeId }),
    setViewport: (viewport) => set({ viewport }),
    setIssues: (issues) => set({ issues }),
    markSaved: () => set({ dirty: false }),
    markDirty: () => set({ dirty: true }),

    undo: () => {
      const { past, nodes, edges, future } = get();
      const previous = past.at(-1);
      if (!previous) return;
      set({
        nodes: previous.nodes,
        edges: previous.edges,
        past: past.slice(0, -1),
        future: [{ nodes, edges }, ...future],
        dirty: true,
        lastHistoryKey: null,
      });
    },

    redo: () => {
      const { past, nodes, edges, future } = get();
      const next = future[0];
      if (!next) return;
      set({
        nodes: next.nodes,
        edges: next.edges,
        past: [...past, { nodes, edges }],
        future: future.slice(1),
        dirty: true,
        lastHistoryKey: null,
      });
    },
  };
});
