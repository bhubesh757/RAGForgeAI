import { Handle, Position, type NodeProps } from "@xyflow/react";
import { AlertCircle } from "lucide-react";
import { memo } from "react";
import { useShallow } from "zustand/react/shallow";

import { StatusBadge } from "@/components/StatusBadge";
import { useFlowEditorContext } from "@/features/flow-builder/editorContext";
import type { EditorNode } from "@/features/flow-builder/types";
import { cn } from "@/lib/cn";
import { formatDuration } from "@/lib/format";
import { useFlowEditorStore } from "@/stores/flowEditorStore";
import type { PortSpec } from "@/types/api";

function PortRow({ port, side }: { port: PortSpec; side: "input" | "output" }) {
  return (
    <div
      className={cn("relative flex items-center py-1 text-xs", side === "output" && "justify-end")}
    >
      <Handle
        id={port.name}
        type={side === "input" ? "target" : "source"}
        position={side === "input" ? Position.Left : Position.Right}
        className="!size-2.5 !border-2 !border-surface !bg-primary"
        aria-label={`${side === "input" ? "Input" : "Output"} ${port.label} (${port.type})`}
      />
      <span className="text-muted-foreground">
        {port.label}
        {side === "input" && !port.required ? " (optional)" : ""}
        <span className="ml-1 font-mono text-[10px] opacity-70">{port.type}</span>
      </span>
    </div>
  );
}

/** Canvas node: title, typed ports, validation and live run status. */
function FlowNodeCardImpl({ id, data, selected }: NodeProps<EditorNode>) {
  const { definitions, runNodes } = useFlowEditorContext();
  const issues = useFlowEditorStore(useShallow((s) => s.issues.filter((i) => i.node_id === id)));
  const definition = definitions.get(data.nodeType);
  const run = runNodes[id];
  const errors = issues.filter((i) => i.severity === "error");

  return (
    <div
      className={cn(
        "w-56 rounded-lg border bg-surface shadow-sm",
        selected ? "border-primary ring-2 ring-primary/30" : "border-border",
        errors.length > 0 && "border-danger",
      )}
    >
      <div className="flex items-start justify-between gap-2 border-b border-border px-3 py-2">
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold">
            {data.label || definition?.display_name || data.nodeType}
          </div>
          <div className="truncate font-mono text-[10px] text-muted-foreground">{id}</div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {errors.length > 0 ? (
            <AlertCircle
              className="size-4 text-danger"
              aria-label={`${errors.length} validation error(s)`}
            />
          ) : null}
          {run ? <StatusBadge status={run.status} /> : null}
        </div>
      </div>
      {definition ? (
        <div className="grid grid-cols-2 gap-2 px-3 py-1.5">
          <div>
            {definition.inputs.map((p) => (
              <PortRow key={p.name} port={p} side="input" />
            ))}
          </div>
          <div>
            {definition.outputs.map((p) => (
              <PortRow key={p.name} port={p} side="output" />
            ))}
          </div>
        </div>
      ) : (
        <p className="px-3 py-2 text-xs text-danger">Unknown node type “{data.nodeType}”.</p>
      )}
      {run?.durationMs !== null && run?.durationMs !== undefined ? (
        <div className="border-t border-border px-3 py-1 text-[10px] text-muted-foreground">
          {formatDuration(run.durationMs)}
        </div>
      ) : null}
    </div>
  );
}

export const FlowNodeCard = memo(FlowNodeCardImpl);
