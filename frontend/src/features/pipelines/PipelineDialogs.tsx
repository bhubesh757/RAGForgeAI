import { CheckCircle2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { CopyButton } from "@/components/CopyButton";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { useDeployPipeline } from "@/hooks/usePipelines";
import { errorMessage } from "@/services/http";

interface SaveDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Updating an existing pipeline (vs creating a new one). */
  updating: boolean;
  initialName: string;
  initialDescription: string;
  pending: boolean;
  error: unknown;
  onSubmit: (values: { name: string; description: string; asNew: boolean }) => void;
}

/** Name/description dialog for saving a pipeline (prefilled when updating). */
export function SavePipelineDialog(props: SaveDialogProps) {
  return (
    <Dialog
      open={props.open}
      onOpenChange={props.onOpenChange}
      title={props.updating ? "Save pipeline" : "Save new pipeline"}
    >
      {/* Remount per opening so the fields start from the current values. */}
      {props.open ? <SaveForm {...props} /> : null}
    </Dialog>
  );
}

function SaveForm({
  onOpenChange,
  updating,
  initialName,
  initialDescription,
  pending,
  error,
  onSubmit,
}: SaveDialogProps) {
  const [name, setName] = useState(initialName);
  const [description, setDescription] = useState(initialDescription);

  const submit = (event: FormEvent, asNew = false) => {
    event.preventDefault();
    onSubmit({ name: name.trim(), description: description.trim(), asNew });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Field id="pipeline-name" label="Name">
        <Input
          id="pipeline-name"
          required
          maxLength={200}
          value={name}
          onChange={(e) => setName(e.target.value)}
          autoFocus
        />
      </Field>
      <Field id="pipeline-description" label="Description">
        <Textarea
          id="pipeline-description"
          rows={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </Field>
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(error)}
        </p>
      ) : null}
      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="secondary" onClick={() => onOpenChange(false)}>
          Cancel
        </Button>
        {updating ? (
          <Button
            variant="secondary"
            disabled={pending || name.trim() === ""}
            onClick={(e) => submit(e, true)}
          >
            Save as new
          </Button>
        ) : null}
        <Button type="submit" disabled={pending || name.trim() === ""}>
          {pending ? "Saving…" : "Save"}
        </Button>
      </div>
    </form>
  );
}

interface DeployDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
  pipelineId: string;
  pipelineName: string;
}

/** Wrap the saved pipeline in a flow and deploy it as a public endpoint. */
export function DeployPipelineDialog({
  open,
  onOpenChange,
  projectId,
  pipelineId,
  pipelineName,
}: DeployDialogProps) {
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Deploy pipeline"
      description="Creates a flow (Input → Knowledge base → Code pipeline → Output) and deploys it."
    >
      {open ? (
        <DeployForm projectId={projectId} pipelineId={pipelineId} pipelineName={pipelineName} />
      ) : null}
    </Dialog>
  );
}

function DeployForm({
  projectId,
  pipelineId,
  pipelineName,
}: Omit<DeployDialogProps, "open" | "onOpenChange">) {
  const deploy = useDeployPipeline(projectId);
  const [name, setName] = useState(pipelineName);

  if (deploy.data) {
    const { flow, deployment } = deploy.data;
    return (
      <div className="flex flex-col gap-3" role="status">
        <p className="flex items-center gap-2 text-sm font-medium text-success">
          <CheckCircle2 className="size-4" aria-hidden /> Deployed “{deployment.name}”
        </p>
        <div className="flex flex-col gap-1">
          <span className="text-xs text-muted-foreground">Invoke URL</span>
          <div className="flex items-center gap-2">
            <code className="min-w-0 flex-1 truncate rounded bg-muted px-2 py-1 text-xs">
              {deployment.invoke_url}
            </code>
            <CopyButton value={deployment.invoke_url} label="Copy invoke URL" />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button asChild size="sm">
            <Link to={`/projects/${projectId}/deployments`}>Open Deployments</Link>
          </Button>
          <Button asChild size="sm" variant="secondary">
            <Link to={`/projects/${projectId}/flows/${flow.id}`}>Open flow in builder</Link>
          </Button>
        </div>
      </div>
    );
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        deploy.mutate({ pipelineId, name: name.trim() });
      }}
    >
      <Field id="pipeline-deploy-name" label="Deployment name">
        <Input
          id="pipeline-deploy-name"
          required
          maxLength={200}
          value={name}
          onChange={(e) => setName(e.target.value)}
          autoFocus
        />
      </Field>
      {deploy.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(deploy.error)}
        </p>
      ) : null}
      <div className="flex justify-end">
        <Button type="submit" disabled={deploy.isPending || name.trim() === ""}>
          {deploy.isPending ? "Deploying…" : "Deploy"}
        </Button>
      </div>
    </form>
  );
}
