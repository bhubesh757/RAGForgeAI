import { Pause, Play, Plus, Rocket, Trash2 } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";

import { CodeBlock } from "@/components/CodeBlock";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CopyButton } from "@/components/CopyButton";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { DEPLOYMENT_SLUG_PATTERN } from "@/config/constants";
import { curlExample, exampleInputs } from "@/features/deployments/curlExample";
import { ConversationsPanel } from "@/features/share/ConversationsPanel";
import { SharePanel } from "@/features/share/SharePanel";
import {
  useCreateDeployment,
  useDeleteDeployment,
  useDeployments,
  useUpdateDeployment,
} from "@/hooks/useDeployments";
import { useFlow, useFlows, useFlowVersions } from "@/hooks/useFlows";
import { formatCount, formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { Deployment } from "@/types/api";

function DeploymentCurl({ projectId, deployment }: { projectId: string; deployment: Deployment }) {
  const flow = useFlow(projectId, deployment.flow_id);
  return (
    <CodeBlock
      label={`curl example for ${deployment.name}`}
      code={curlExample(deployment.invoke_url, exampleInputs(flow.data?.graph))}
    />
  );
}

/** A disclosure whose content mounts (and fetches) only once it has been opened. */
function LazyDetails({ summary, children }: { summary: string; children: () => ReactNode }) {
  const [opened, setOpened] = useState(false);
  return (
    <details onToggle={(e) => e.currentTarget.open && setOpened(true)}>
      <summary className="cursor-pointer text-sm font-medium">{summary}</summary>
      {opened ? <div className="mt-3">{children()}</div> : null}
    </details>
  );
}

function slugify(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
}

function CreateDeploymentDialog({
  open,
  onOpenChange,
  projectId,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
}) {
  const flows = useFlows(projectId);
  const create = useCreateDeployment(projectId);
  const [flowId, setFlowId] = useState("");
  const [versionId, setVersionId] = useState("");
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const versions = useFlowVersions(projectId, flowId, flowId !== "");
  const selectedFlow = flows.data?.find((f) => f.id === flowId);
  const slugInvalid = slug !== "" && !DEPLOYMENT_SLUG_PATTERN.test(slug);
  const noVersions = selectedFlow !== undefined && selectedFlow.latest_version === 0;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate(
      {
        flow_id: flowId,
        name: name.trim(),
        ...(slug ? { slug } : {}),
        ...(versionId ? { flow_version_id: versionId } : {}),
      },
      { onSuccess: () => onOpenChange(false) },
    );
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="New deployment"
      description="Publish a flow version as an authenticated HTTP endpoint."
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field
          id="deploy-flow"
          label="Flow"
          error={noVersions ? "This flow has no versions yet. Create one in the builder." : null}
        >
          <Select
            id="deploy-flow"
            aria-describedby="deploy-flow-desc"
            required
            value={flowId}
            onChange={(e) => {
              setFlowId(e.target.value);
              setVersionId("");
              const flow = flows.data?.find((f) => f.id === e.target.value);
              if (flow && name === "") {
                setName(flow.name);
                setSlug(slugify(flow.name));
              }
            }}
          >
            <option value="">{flows.isLoading ? "Loading flows…" : "Select a flow…"}</option>
            {flows.data?.map((flow) => (
              <option key={flow.id} value={flow.id}>
                {flow.name}
                {flow.latest_version > 0 ? ` (v${flow.latest_version})` : " (no versions)"}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="deploy-version" label="Version" hint="Deployments pin an immutable version.">
          <Select
            id="deploy-version"
            aria-describedby="deploy-version-desc"
            disabled={flowId === "" || noVersions}
            value={versionId}
            onChange={(e) => setVersionId(e.target.value)}
          >
            <option value="">Latest version</option>
            {versions.data
              ?.slice()
              .sort((a, b) => b.version - a.version)
              .map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.version}
                  {v.note ? ` — ${v.note}` : ""}
                </option>
              ))}
          </Select>
        </Field>
        <Field id="deploy-name" label="Name">
          <Input
            id="deploy-name"
            required
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        <Field
          id="deploy-slug"
          label="Slug"
          hint="Used in the invoke URL. 3–48 lowercase letters, digits or dashes; leave blank to generate."
          error={slugInvalid ? "Use 3–48 lowercase letters, digits or dashes." : null}
        >
          <Input
            id="deploy-slug"
            aria-describedby="deploy-slug-desc"
            aria-invalid={slugInvalid || undefined}
            className="font-mono"
            value={slug}
            onChange={(e) => setSlug(e.target.value.toLowerCase())}
          />
        </Field>
        {create.error ? (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(create.error)}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            type="submit"
            disabled={
              create.isPending || flowId === "" || name.trim() === "" || slugInvalid || noVersions
            }
          >
            {create.isPending ? "Deploying…" : "Deploy"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** Flow deployments: authenticated endpoints with pause/resume, invoke URL and curl example. */
export function DeploymentsPage() {
  const { projectId = "" } = useParams();
  const deployments = useDeployments(projectId);
  const update = useUpdateDeployment(projectId);
  const remove = useDeleteDeployment(projectId);
  const [createOpen, setCreateOpen] = useState(false);
  const [deleting, setDeleting] = useState<Deployment | null>(null);

  const createButton = (
    <Button onClick={() => setCreateOpen(true)}>
      <Plus /> New deployment
    </Button>
  );

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6">
      <PageHeader
        title="Deployments"
        description="Each deployment serves one flow version. Call it with an API key, or share it as a public chat and website widget."
        actions={createButton}
      />
      {update.error ? (
        <p role="alert" className="mb-4 text-sm text-danger">
          {errorMessage(update.error)}
        </p>
      ) : null}
      {deployments.isLoading ? <LoadingState label="Loading deployments" /> : null}
      {deployments.error ? (
        <ErrorState error={deployments.error} onRetry={() => void deployments.refetch()} />
      ) : null}
      {deployments.data?.length === 0 ? (
        <EmptyState
          icon={<Rocket />}
          title="No deployments yet"
          description="Save a version of a flow, then deploy it to get an HTTP endpoint you can call from any app."
          action={createButton}
        />
      ) : null}
      <ul className="space-y-4">
        {deployments.data?.map((d) => {
          const active = d.status === "active";
          return (
            <li key={d.id}>
              <Card className="space-y-3 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h2 className="flex flex-wrap items-center gap-2 font-semibold">
                      {d.name}
                      <Badge tone={active ? "success" : "warning"}>{d.status}</Badge>
                      <Badge tone="info">v{d.flow_version_number}</Badge>
                    </h2>
                    <p className="mt-1 text-xs text-muted-foreground">
                      <span className="font-mono">{d.slug}</span> ·{" "}
                      <Link
                        className="text-primary hover:underline"
                        to={`/projects/${projectId}/flows/${d.flow_id}`}
                      >
                        Open flow
                      </Link>{" "}
                      · {formatCount(d.invocation_count)} invocations · Last invoked{" "}
                      {d.last_invoked_at ? formatDateTime(d.last_invoked_at) : "never"}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={update.isPending}
                      onClick={() =>
                        update.mutate({
                          id: d.id,
                          input: { status: active ? "paused" : "active" },
                        })
                      }
                    >
                      {active ? <Pause aria-hidden /> : <Play aria-hidden />}
                      {active ? "Pause" : "Resume"}
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`Delete deployment ${d.name}`}
                      onClick={() => {
                        remove.reset();
                        setDeleting(d);
                      }}
                    >
                      <Trash2 aria-hidden /> Delete
                    </Button>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <code
                    aria-label={`Invoke URL for ${d.name}`}
                    className="min-w-0 flex-1 overflow-x-auto rounded-md border border-border bg-muted px-3 py-1.5 font-mono text-xs whitespace-nowrap"
                  >
                    POST {d.invoke_url}
                  </code>
                  <CopyButton value={d.invoke_url} label={`Copy invoke URL for ${d.name}`} />
                </div>
                <details>
                  <summary className="cursor-pointer text-sm font-medium">curl example</summary>
                  <div className="mt-2">
                    <DeploymentCurl projectId={projectId} deployment={d} />
                    <p className="mt-2 text-xs text-muted-foreground">
                      Set <code className="font-mono">RAGFORGE_API_KEY</code> to a key from{" "}
                      <Link
                        className="text-primary hover:underline"
                        to={`/projects/${projectId}/api-keys`}
                      >
                        API keys
                      </Link>
                      . Inputs are keyed by Input node ID.
                    </p>
                  </div>
                </details>
                <LazyDetails summary="Share & embed">
                  {() => <SharePanel projectId={projectId} deployment={d} />}
                </LazyDetails>
                <LazyDetails summary="Conversations">
                  {() => <ConversationsPanel projectId={projectId} deploymentId={d.id} />}
                </LazyDetails>
              </Card>
            </li>
          );
        })}
      </ul>

      {createOpen ? (
        <CreateDeploymentDialog open onOpenChange={setCreateOpen} projectId={projectId} />
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={`Delete ${deleting?.name ?? "deployment"}?`}
        description="The endpoint stops working immediately. Past runs stay in Runs."
        confirmLabel="Delete deployment"
        pending={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })
        }
      />
    </div>
  );
}
