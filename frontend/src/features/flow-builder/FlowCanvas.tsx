import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  useReactFlow,
  type Connection,
  type IsValidConnection,
} from "@xyflow/react";
import { useCallback, type DragEvent } from "react";

import { PALETTE_DRAG_MIME } from "@/config/constants";
import { connectionError } from "@/features/flow-builder/connectionRules";
import { useFlowEditorContext } from "@/features/flow-builder/editorContext";
import { FlowNodeCard } from "@/features/flow-builder/FlowNodeCard";
import { EDITOR_NODE_KIND, type EditorEdge } from "@/features/flow-builder/types";
import { useFlowEditorStore } from "@/stores/flowEditorStore";
import { useThemeStore } from "@/stores/themeStore";

const NODE_TYPES = { [EDITOR_NODE_KIND]: FlowNodeCard };

interface FlowCanvasProps {
  /** Called when a palette item is dropped on the canvas. */
  onDropNodeType: (nodeType: string, position: { x: number; y: number }) => void;
  /** Called with a user-facing reason when a connection is rejected. */
  onConnectionRejected: (reason: string) => void;
}

/** React Flow canvas bound to the editor store (zoom, pan, minimap, fit view, drop target). */
export function FlowCanvas({ onDropNodeType, onConnectionRejected }: FlowCanvasProps) {
  const { definitions } = useFlowEditorContext();
  const nodes = useFlowEditorStore((s) => s.nodes);
  const edges = useFlowEditorStore((s) => s.edges);
  const viewport = useFlowEditorStore((s) => s.viewport);
  const onNodesChange = useFlowEditorStore((s) => s.onNodesChange);
  const onEdgesChange = useFlowEditorStore((s) => s.onEdgesChange);
  const connect = useFlowEditorStore((s) => s.connect);
  const select = useFlowEditorStore((s) => s.select);
  const setViewport = useFlowEditorStore((s) => s.setViewport);
  const { screenToFlowPosition } = useReactFlow();
  const colorMode = useThemeStore((s) => s.resolved);

  const isValidConnection: IsValidConnection<EditorEdge> = useCallback(
    (c) => connectionError(c, nodes, edges, definitions) === null,
    [nodes, edges, definitions],
  );

  const onConnect = useCallback(
    (c: Connection) => {
      const reason = connectionError(c, nodes, edges, definitions);
      if (reason) {
        onConnectionRejected(reason);
        return;
      }
      connect(c.source, c.sourceHandle ?? "", c.target, c.targetHandle ?? "");
    },
    [nodes, edges, definitions, connect, onConnectionRejected],
  );

  const onDragOver = (event: DragEvent) => {
    if (event.dataTransfer.types.includes(PALETTE_DRAG_MIME)) {
      event.preventDefault();
      event.dataTransfer.dropEffect = "move";
    }
  };

  const onDrop = (event: DragEvent) => {
    const nodeType = event.dataTransfer.getData(PALETTE_DRAG_MIME);
    if (!nodeType) return;
    event.preventDefault();
    onDropNodeType(nodeType, screenToFlowPosition({ x: event.clientX, y: event.clientY }));
  };

  return (
    <div className="h-full w-full" onDragOver={onDragOver} onDrop={onDrop}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        colorMode={colorMode}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        isValidConnection={isValidConnection}
        onNodeClick={(_, node) => select(node.id)}
        onPaneClick={() => select(null)}
        onMoveEnd={(_, vp) => setViewport(vp)}
        defaultViewport={viewport ?? undefined}
        fitView={viewport === null}
        deleteKeyCode={["Backspace", "Delete"]}
        defaultEdgeOptions={{ animated: false }}
        proOptions={{ hideAttribution: false }}
        aria-label="Flow canvas"
      >
        <Background gap={16} />
        <Controls showInteractive={false} />
        <MiniMap pannable zoomable ariaLabel="Flow minimap" />
      </ReactFlow>
    </div>
  );
}
