/** Editor-side node/edge types used with React Flow. */

import type { Edge, Node } from "@xyflow/react";

import type { JsonObject } from "@/types/api";

/** Data carried by each canvas node. `nodeType` is the backend registry ID. */
export type EditorNodeData = {
  nodeType: string;
  label: string;
  config: JsonObject;
  /** Layout-only metadata preserved from the saved graph. */
  ui: JsonObject;
};

export type EditorNode = Node<EditorNodeData, "flowNode">;
export type EditorEdge = Edge;

/** React Flow node component type key. */
export const EDITOR_NODE_KIND = "flowNode" as const;
