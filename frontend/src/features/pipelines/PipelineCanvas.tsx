import { Background, Controls, ReactFlow } from "@xyflow/react";
import { useMemo } from "react";

import { StageNode, TerminalNode } from "@/features/pipelines/PipelineNodes";
import type { RunState } from "@/features/pipelines/runState";
import { STAGE_NODE, TERMINAL_NODE, toFlowElements } from "@/features/pipelines/topology";
import { useThemeStore } from "@/stores/themeStore";
import type { PipelineTopology } from "@/types/pipelines";

const NODE_TYPES = { [STAGE_NODE]: StageNode, [TERMINAL_NODE]: TerminalNode };

interface PipelineCanvasProps {
  topology: PipelineTopology;
  run: RunState;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
}

/** Read-only React Flow view of the compiled LangGraph, animated by the live run. */
export function PipelineCanvas({ topology, run, selectedId, onSelect }: PipelineCanvasProps) {
  const colorMode = useThemeStore((s) => s.resolved);
  const { nodes, edges } = useMemo(
    () => toFlowElements(topology, run, selectedId),
    [topology, run, selectedId],
  );
  // Remount when the graph shape changes so fitView frames the new topology.
  const shapeKey = useMemo(() => topology.nodes.map((n) => n.id).join("|"), [topology]);

  return (
    <div className="h-[420px] w-full">
      <ReactFlow
        key={shapeKey}
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        colorMode={colorMode}
        fitView
        fitViewOptions={{ padding: 0.15 }}
        nodesDraggable={false}
        nodesConnectable={false}
        edgesFocusable={false}
        deleteKeyCode={null}
        minZoom={0.3}
        onNodeClick={(_, node) => {
          if (node.type === STAGE_NODE) onSelect(node.id === selectedId ? null : node.id);
        }}
        onPaneClick={() => onSelect(null)}
        aria-label="Pipeline graph"
      >
        <Background gap={16} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
