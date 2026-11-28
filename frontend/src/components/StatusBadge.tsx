import { Loader2 } from "lucide-react";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import type { DocumentStatus, MessageStatus, NodeRunStatus, RunStatus } from "@/types/api";

type AnyStatus = RunStatus | NodeRunStatus | DocumentStatus | MessageStatus;

const TONES: Record<AnyStatus, BadgeTone> = {
  queued: "neutral",
  pending: "neutral",
  running: "info",
  processing: "info",
  succeeded: "success",
  indexed: "success",
  complete: "success",
  failed: "danger",
  cancelled: "warning",
  skipped: "neutral",
  deleted: "neutral",
};

const IN_PROGRESS: ReadonlySet<AnyStatus> = new Set(["running", "processing", "queued", "pending"]);

/** Colored badge for run, node, document and message statuses. */
export function StatusBadge({ status }: { status: AnyStatus }) {
  return (
    <Badge tone={TONES[status]}>
      {IN_PROGRESS.has(status) ? <Loader2 className="size-3 animate-spin" aria-hidden /> : null}
      {status}
    </Badge>
  );
}
