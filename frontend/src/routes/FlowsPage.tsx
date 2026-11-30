import { LayoutTemplate, Plus, Sparkles, Trash2, Workflow } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { NameDescriptionDialog } from "@/components/NameDescriptionDialog";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { GenerateFlowDialog } from "@/features/ai/GenerateFlowDialog";
import { TemplateGalleryDialog } from "@/features/flows/TemplateGalleryDialog";
import { useCreateFlow, useDeleteFlow, useFlows } from "@/hooks/useFlows";
import { formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";

/** List, create and delete visual flows. */
export function FlowsPage() {
  const { projectId = "" } = useParams();
  const flows = useFlows(projectId);
  const create = useCreateFlow(projectId);
  const remove = useDeleteFlow(projectId);
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [templatesOpen, setTemplatesOpen] = useState(false);
  const [generateOpen, setGenerateOpen] = useState(false);

  const createButton = (
    <Button onClick={() => setOpen(true)}>
      <Plus /> New flow
    </Button>
  );

  const templateButton = (
    <Button variant="secondary" onClick={() => setTemplatesOpen(true)}>
      <LayoutTemplate /> New from template
    </Button>
  );

  const generateButton = (
    <Button variant="secondary" onClick={() => setGenerateOpen(true)}>
      <Sparkles /> Generate with AI
    </Button>
  );

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <PageHeader
        title="Flows"
        description="Design workflows visually and run them on the shared runtime."
        actions={
          <>
            {generateButton}
            {templateButton}
            {createButton}
          </>
        }
      />
      {remove.error ? (
        <p role="alert" className="mb-4 text-sm text-danger">
          {errorMessage(remove.error)}
        </p>
      ) : null}
      {flows.isLoading ? <LoadingState label="Loading flows" /> : null}
      {flows.error ? <ErrorState error={flows.error} onRetry={() => void flows.refetch()} /> : null}
      {flows.data?.length === 0 ? (
        <EmptyState
          icon={<Workflow />}
          title="No flows yet"
          description="Create a flow, then drag Input, Knowledge Base, Retriever, Prompt Template, LLM and Output nodes onto the canvas, or start from a template such as agentic RAG."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              {templateButton}
              {createButton}
            </div>
          }
        />
      ) : null}
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {flows.data?.map((flow) => (
          <li key={flow.id}>
            <Card className="flex h-full flex-col">
              <Link to={flow.id} className="flex flex-1 flex-col gap-2 p-4">
                <span className="font-semibold">{flow.name}</span>
                <span className="line-clamp-2 text-sm text-muted-foreground">
                  {flow.description || "No description"}
                </span>
                <span className="mt-auto flex flex-wrap gap-2 text-xs text-muted-foreground">
                  <Badge>{flow.node_count} nodes</Badge>
                  <Badge tone={flow.latest_version > 0 ? "info" : "neutral"}>
                    {flow.latest_version > 0 ? `v${flow.latest_version}` : "Draft only"}
                  </Badge>
                  <span>Updated {formatDateTime(flow.updated_at)}</span>
                </span>
              </Link>
              <div className="flex justify-end border-t border-border p-2">
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete flow ${flow.name}`}
                  disabled={remove.isPending}
                  onClick={() => {
                    if (window.confirm(`Delete flow “${flow.name}” and its versions?`))
                      remove.mutate(flow.id);
                  }}
                >
                  <Trash2 /> Delete
                </Button>
              </div>
            </Card>
          </li>
        ))}
      </ul>
      {templatesOpen ? (
        <TemplateGalleryDialog
          open
          onOpenChange={setTemplatesOpen}
          projectId={projectId}
          onCreated={(flow) => {
            setTemplatesOpen(false);
            navigate(flow.id);
          }}
        />
      ) : null}
      {generateOpen ? (
        <GenerateFlowDialog
          open
          onOpenChange={setGenerateOpen}
          projectId={projectId}
          onOpenFlow={(id) => {
            setGenerateOpen(false);
            navigate(id);
          }}
        />
      ) : null}
      <NameDescriptionDialog
        key={open ? "open" : "closed"}
        open={open}
        onOpenChange={setOpen}
        title="New flow"
        submitLabel="Create flow"
        pending={create.isPending}
        error={create.error}
        onSubmit={(values) =>
          create.mutate(values, {
            onSuccess: (flow) => {
              setOpen(false);
              navigate(flow.id);
            },
          })
        }
      />
    </div>
  );
}
