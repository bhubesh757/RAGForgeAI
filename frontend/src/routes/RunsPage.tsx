import { History } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { Select } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { RunsTable } from "@/features/runs/RunsTable";
import { useRuns } from "@/hooks/useRuns";
import type { RunSource } from "@/types/api";

/** Run history across flows and the playground, filterable by source. */
export function RunsPage() {
  const { projectId = "" } = useParams();
  const [source, setSource] = useState<RunSource | "">("");
  const runs = useRuns(projectId, { source: source || undefined });

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <PageHeader
        title="Runs"
        description="Every flow and playground execution with status, latency and token usage."
        actions={
          <Select
            aria-label="Filter by source"
            value={source}
            onChange={(e) => setSource(e.target.value as RunSource | "")}
            className="w-44"
          >
            <option value="">All sources</option>
            <option value="flow">Flows</option>
            <option value="playground">Playground</option>
          </Select>
        }
      />
      {runs.isLoading ? <LoadingState label="Loading runs" /> : null}
      {runs.error ? <ErrorState error={runs.error} onRetry={() => void runs.refetch()} /> : null}
      {runs.data?.length === 0 ? (
        <EmptyState
          icon={<History />}
          title="No runs"
          description="Runs appear here after you run a flow or ask a question in the playground."
        />
      ) : null}
      {runs.data && runs.data.length > 0 ? (
        <RunsTable projectId={projectId} runs={runs.data} />
      ) : null}
    </div>
  );
}
