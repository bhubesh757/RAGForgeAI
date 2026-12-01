import { BookOpen, FileText, History, MessagesSquare, Workflow } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { GettingStarted } from "@/features/onboarding/GettingStarted";
import { RunsTable } from "@/features/runs/RunsTable";
import { useProjectOverview } from "@/hooks/useProjects";

/** Project overview: real counts and recent runs, with next-step guidance. */
export function ProjectOverviewPage() {
  const { projectId = "" } = useParams();
  const overview = useProjectOverview(projectId);

  if (overview.isLoading) return <LoadingState label="Loading overview" />;
  if (overview.error)
    return (
      <div className="p-6">
        <ErrorState error={overview.error} onRetry={() => void overview.refetch()} />
      </div>
    );
  const data = overview.data;
  if (!data) return null;

  const stats = [
    {
      label: "Knowledge bases",
      value: data.counts.knowledge_bases,
      icon: BookOpen,
      to: "knowledge-bases",
    },
    { label: "Documents", value: data.counts.documents, icon: FileText, to: "knowledge-bases" },
    { label: "Flows", value: data.counts.flows, icon: Workflow, to: "flows" },
    { label: "Runs", value: data.counts.runs, icon: History, to: "runs" },
  ];

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <PageHeader
        title={data.project.name}
        description={data.project.description || undefined}
        actions={
          <Button asChild>
            <Link to="playground">
              <MessagesSquare /> Open playground
            </Link>
          </Button>
        }
      />
      {data.onboarding ? <GettingStarted projectId={projectId} state={data.onboarding} /> : null}
      <ul className="mb-8 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map(({ label, value, icon: Icon, to }) => (
          <li key={label}>
            <Card>
              <Link to={to} className="flex items-center gap-3 p-4">
                <Icon className="size-5 text-primary" aria-hidden />
                <div>
                  <div className="text-2xl font-semibold tabular-nums">{value}</div>
                  <div className="text-xs text-muted-foreground">{label}</div>
                </div>
              </Link>
            </Card>
          </li>
        ))}
      </ul>
      <h2 className="mb-3 text-base font-semibold">Recent runs</h2>
      {data.recent_runs.length === 0 ? (
        <EmptyState
          title="No runs yet"
          description={
            data.counts.knowledge_bases === 0
              ? "Create a knowledge base and upload a document, then ask a question in the playground."
              : "Ask a question in the playground or run a flow to see execution traces here."
          }
          action={
            <Button variant="secondary" asChild>
              <Link to={data.counts.knowledge_bases === 0 ? "knowledge-bases" : "playground"}>
                {data.counts.knowledge_bases === 0 ? "Create a knowledge base" : "Go to playground"}
              </Link>
            </Button>
          }
        />
      ) : (
        <RunsTable projectId={projectId} runs={data.recent_runs} />
      )}
    </div>
  );
}
