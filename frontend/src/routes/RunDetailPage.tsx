import { ChevronLeft, Square } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { isTerminalRunStatus } from "@/features/runs/runTrace";
import { RunTracePanel } from "@/features/runs/RunTracePanel";
import { useCancelRun, useLiveRunTrace } from "@/hooks/useRuns";
import { errorMessage } from "@/services/http";

/** Full-page execution inspector for a single run (live while running). */
export function RunDetailPage() {
  const { projectId = "", runId = "" } = useParams();
  const trace = useLiveRunTrace(projectId, runId);
  const cancel = useCancelRun(projectId);
  const running = trace.state !== null && !isTerminalRunStatus(trace.state.status);
  const flowId = trace.detail?.flow_id;

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6">
      <Link
        to=".."
        relative="path"
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ChevronLeft className="size-4" aria-hidden /> Runs
      </Link>
      <PageHeader
        title="Run details"
        description={
          trace.detail
            ? `Source: ${trace.detail.source}${trace.detail.flow_version ? ` · version v${trace.detail.flow_version}` : ""}`
            : undefined
        }
        actions={
          <>
            {flowId ? (
              <Button variant="secondary" asChild>
                <Link to={`/projects/${projectId}/flows/${flowId}`}>Open flow</Link>
              </Button>
            ) : null}
            {running ? (
              <Button
                variant="danger"
                disabled={cancel.isPending}
                onClick={() => cancel.mutate(runId)}
              >
                <Square /> Cancel run
              </Button>
            ) : null}
          </>
        }
      />
      {cancel.error ? (
        <p role="alert" className="mb-4 text-sm text-danger">
          {errorMessage(cancel.error)}
        </p>
      ) : null}
      {trace.detail && Object.keys(trace.detail.inputs).length > 0 ? (
        <section className="mb-4">
          <h2 className="mb-1 text-sm font-semibold">Inputs</h2>
          <dl className="space-y-1 text-sm">
            {Object.entries(trace.detail.inputs).map(([key, value]) => (
              <div key={key} className="flex gap-2">
                <dt className="font-mono text-xs text-muted-foreground">{key}</dt>
                <dd className="break-words">
                  {typeof value === "string" ? value : JSON.stringify(value)}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ) : null}
      <RunTracePanel trace={trace} />
    </div>
  );
}
