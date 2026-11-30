import { Handle, Position, type NodeProps } from "@xyflow/react";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { memo } from "react";

import type { NodeStatus } from "@/features/pipelines/runState";
import {
  LOOP_SOURCE_HANDLE,
  LOOP_TARGET_HANDLE,
  type PipelineFlowNode,
} from "@/features/pipelines/topology";
import { cn } from "@/lib/cn";
import { formatDuration } from "@/lib/format";

const HIDDEN_HANDLE = "!size-1.5 !min-h-0 !min-w-0 !border-0 !bg-transparent";

const STATUS_BORDER: Record<NodeStatus, string> = {
  idle: "border-border",
  running: "border-primary ring-2 ring-primary/30",
  done: "border-success",
  failed: "border-danger",
};

function StatusLine({
  status,
  durationMs,
  runs,
}: Pick<PipelineFlowNode["data"]["run"], "status"> & {
  durationMs: number | null;
  runs: number;
}) {
  if (status === "running") {
    return (
      <span className="inline-flex items-center gap-1 text-primary">
        <Loader2 className="size-3 animate-spin" aria-hidden /> running
      </span>
    );
  }
  if (status === "done") {
    return (
      <span className="inline-flex items-center gap-1 text-success">
        <CheckCircle2 className="size-3" aria-hidden /> {formatDuration(durationMs)}
        {runs > 1 ? <span className="text-muted-foreground">· ×{runs}</span> : null}
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span className="inline-flex items-center gap-1 text-danger">
        <XCircle className="size-3" aria-hidden /> failed
      </span>
    );
  }
  return <span className="text-muted-foreground">idle</span>;
}

/** A LangGraph stage: label, technique and live status. */
function StageNodeImpl({ data }: NodeProps<PipelineFlowNode>) {
  const { topology, run, selected } = data;
  return (
    <div
      data-testid={`pipeline-node-${topology.id}`}
      data-status={run.status}
      title={topology.description}
      className={cn(
        "w-48 cursor-pointer rounded-lg border-2 bg-surface px-3 py-2 shadow-sm transition-colors",
        STATUS_BORDER[run.status],
        selected && "outline-2 outline-offset-2 outline-primary",
      )}
    >
      <Handle type="target" position={Position.Left} className={HIDDEN_HANDLE} />
      <Handle
        id={LOOP_TARGET_HANDLE}
        type="target"
        position={Position.Bottom}
        className={HIDDEN_HANDLE}
      />
      <div className="truncate text-sm font-semibold">{topology.label}</div>
      <div className="truncate text-[11px] text-muted-foreground">{topology.technique}</div>
      <div className="mt-1 text-[11px]" aria-label={`${topology.label} status: ${run.status}`}>
        <StatusLine status={run.status} durationMs={run.durationMs} runs={run.runs} />
      </div>
      <Handle type="source" position={Position.Right} className={HIDDEN_HANDLE} />
      <Handle
        id={LOOP_SOURCE_HANDLE}
        type="source"
        position={Position.Bottom}
        className={HIDDEN_HANDLE}
      />
    </div>
  );
}

/** START / END pill. */
function TerminalNodeImpl({ data }: NodeProps<PipelineFlowNode>) {
  const { topology, run } = data;
  const isStart = topology.id === "__start__";
  return (
    <div
      data-testid={`pipeline-node-${topology.id}`}
      className={cn(
        "rounded-full border-2 bg-muted px-3 py-1 text-[11px] font-semibold tracking-wide uppercase",
        run.status === "done"
          ? "border-success text-success"
          : "border-border text-muted-foreground",
      )}
    >
      {isStart ? null : <Handle type="target" position={Position.Left} className={HIDDEN_HANDLE} />}
      {topology.label}
      {isStart ? (
        <Handle type="source" position={Position.Right} className={HIDDEN_HANDLE} />
      ) : null}
    </div>
  );
}

export const StageNode = memo(StageNodeImpl);
export const TerminalNode = memo(TerminalNodeImpl);
