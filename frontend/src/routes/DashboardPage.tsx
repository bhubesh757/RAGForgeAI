import { FolderKanban, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { NameDescriptionDialog } from "@/components/NameDescriptionDialog";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { SampleProjectButton } from "@/features/onboarding/SampleProjectButton";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useCreateProject, useProjects } from "@/hooks/useProjects";
import { formatDateTime } from "@/lib/format";

/** Project dashboard: list, create, and first-run guidance. */
export function DashboardPage() {
  const projects = useProjects();
  const create = useCreateProject();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  const createButton = (
    <Button onClick={() => setOpen(true)}>
      <Plus /> New project
    </Button>
  );
  const headerActions = (
    <div className="flex flex-wrap gap-2">
      <SampleProjectButton />
      {createButton}
    </div>
  );

  return (
    <div className="mx-auto h-full max-w-6xl overflow-y-auto p-4 sm:p-6">
      <PageHeader
        title="Projects"
        description="Each project holds its knowledge bases, flows, playground sessions and runs."
        actions={headerActions}
      />
      {projects.isLoading ? <LoadingState label="Loading projects" /> : null}
      {projects.error ? (
        <ErrorState error={projects.error} onRetry={() => void projects.refetch()} />
      ) : null}
      {projects.data?.length === 0 ? (
        <EmptyState
          icon={<FolderKanban />}
          title="Create your first project"
          description="Start with a project, add a knowledge base and upload a document, then ask questions in the playground or build a flow. Or explore a ready-made sample: documents, a flow, a deployment and an evaluation, no API key needed."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              {createButton}
              <SampleProjectButton variant="primary" />
            </div>
          }
        />
      ) : null}
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {projects.data?.map((project) => (
          <li key={project.id}>
            <Card className="h-full transition-shadow hover:shadow-md">
              <Link to={`/projects/${project.id}`} className="flex h-full flex-col gap-2 p-4">
                <span className="font-semibold">{project.name}</span>
                <span className="line-clamp-2 flex-1 text-sm text-muted-foreground">
                  {project.description || "No description"}
                </span>
                <span className="text-xs text-muted-foreground">
                  Last updated {formatDateTime(project.updated_at)}
                </span>
              </Link>
            </Card>
          </li>
        ))}
      </ul>
      <NameDescriptionDialog
        key={open ? "open" : "closed"}
        open={open}
        onOpenChange={setOpen}
        title="New project"
        submitLabel="Create project"
        pending={create.isPending}
        error={create.error}
        onSubmit={(values) =>
          create.mutate(values, {
            onSuccess: (project) => {
              setOpen(false);
              navigate(`/projects/${project.id}`);
            },
          })
        }
      />
    </div>
  );
}
