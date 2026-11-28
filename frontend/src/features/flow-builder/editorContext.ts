/** Read-only data the canvas node renderer needs from the page (definitions, live run state). */

import { createContext, useContext } from "react";

import type { LiveNodeState } from "@/features/runs/runTrace";
import type { NodeDefinition } from "@/types/api";

export interface FlowEditorContextValue {
  definitions: Map<string, NodeDefinition>;
  runNodes: Record<string, LiveNodeState>;
}

export const FlowEditorContext = createContext<FlowEditorContextValue>({
  definitions: new Map(),
  runNodes: {},
});

export function useFlowEditorContext(): FlowEditorContextValue {
  return useContext(FlowEditorContext);
}
