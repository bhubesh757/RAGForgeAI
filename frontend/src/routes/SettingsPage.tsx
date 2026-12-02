import { useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { useEmbeddingProviders, useLlmProviders } from "@/hooks/useCatalog";
import { AuditLogSection } from "@/features/audit/AuditLogSection";
import { useDeleteProject, useProject, useUpdateProject } from "@/hooks/useProjects";
import { errorMessage } from "@/services/http";
import type { Project } from "@/types/api";

function ProjectForm({ project }: { project: Project }) {
  const update = useUpdateProject(project.id);
  const [name, setName] = useState(project.name);
  const [description, setDescription] = useState(project.description);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    update.mutate({ name: name.trim(), description: description.trim() });
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <Field id="project-name" label="Name">
        <Input
          id="project-name"
          required
          maxLength={200}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </Field>
      <Field id="project-description" label="Description">
        <Textarea
          id="project-description"
          rows={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </Field>
      {update.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(update.error)}
        </p>
      ) : null}
      {update.isSuccess ? (
        <p role="status" className="text-sm text-success">
          Saved.
        </p>
      ) : null}
      <Button type="submit" disabled={update.isPending || name.trim() === ""}>
        {update.isPending ? "Saving…" : "Save changes"}
      </Button>
    </form>
  );
}

/** Project settings, provider status (secrets are never shown), and project deletion. */
export function SettingsPage() {
  const { projectId = "" } = useParams();
  const project = useProject(projectId);
  const embedding = useEmbeddingProviders();
  const llm = useLlmProviders();
  const remove = useDeleteProject();
  const navigate = useNavigate();

  if (project.isLoading) return <LoadingState label="Loading settings" />;
  if (project.error)
    return (
      <div className="p-6">
        <ErrorState error={project.error} onRetry={() => void project.refetch()} />
      </div>
    );
  if (!project.data) return null;
  const projectName = project.data.name;

  const providerRows = [
    ...(embedding.data ?? []).map((p) => ({
      kind: "Embedding",
      id: p.id,
      name: p.display_name,
      detail: `${p.model} · ${p.dimension}d`,
      configured: p.configured,
      demo: p.local_demo,
    })),
    ...(llm.data ?? []).map((p) => ({
      kind: "LLM",
      id: p.id,
      name: p.display_name,
      detail: p.default_model,
      configured: p.configured,
      demo: p.local_demo,
    })),
  ];

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-4 sm:p-6">
      <PageHeader title="Settings" />
      <Card className="p-5">
        <h2 className="mb-4 text-base font-semibold">Project</h2>
        <ProjectForm key={project.data.updated_at} project={project.data} />
      </Card>

      <Card className="p-5">
        <h2 className="mb-1 text-base font-semibold">Providers</h2>
        <p className="mb-4 text-sm text-muted-foreground">
          Credentials are configured on the server through environment variables; the UI only shows
          whether a provider is configured.
        </p>
        {embedding.error || llm.error ? <ErrorState error={embedding.error ?? llm.error} /> : null}
        <ul className="divide-y divide-border">
          {providerRows.map((p) => (
            <li
              key={`${p.kind}-${p.id}`}
              className="flex flex-wrap items-center gap-2 py-2 text-sm"
            >
              <Badge>{p.kind}</Badge>
              <span className="font-medium">{p.name}</span>
              <span className="text-muted-foreground">{p.detail}</span>
              <span className="ml-auto flex gap-1">
                {p.demo ? <Badge tone="warning">local demo</Badge> : null}
                <Badge tone={p.configured ? "success" : "neutral"}>
                  {p.configured ? "configured" : "not configured"}
                </Badge>
              </span>
            </li>
          ))}
        </ul>
      </Card>

      <Card className="border-danger/40 p-5">
        <h2 className="mb-1 text-base font-semibold text-danger">Delete project</h2>
        <p className="mb-4 text-sm text-muted-foreground">
          Removes all knowledge bases, documents, flows, sessions and runs. This cannot be undone.
        </p>
        {remove.error ? (
          <p role="alert" className="mb-2 text-sm text-danger">
            {errorMessage(remove.error)}
          </p>
        ) : null}
        <Button
          variant="danger"
          disabled={remove.isPending}
          onClick={() => {
            if (
              window.prompt(`Type the project name (${projectName}) to confirm deletion.`) !==
              projectName
            )
              return;
            remove.mutate(projectId, { onSuccess: () => navigate("/", { replace: true }) });
          }}
        >
          Delete project
        </Button>
      </Card>
      <AuditLogSection projectId={projectId} />
    </div>
  );
}
