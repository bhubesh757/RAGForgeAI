import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { useCreateFlowVersion, useFlowVersions, useRestoreFlowVersion } from "@/hooks/useFlows";
import { formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { Flow } from "@/types/api";

interface VersionsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
  flowId: string;
  /** Unsaved edits block versioning (versions snapshot the saved draft). */
  dirty: boolean;
  onRestored: (flow: Flow) => void;
}

/** Create immutable versions of the saved draft and restore earlier ones. */
export function VersionsDialog({
  open,
  onOpenChange,
  projectId,
  flowId,
  dirty,
  onRestored,
}: VersionsDialogProps) {
  const [note, setNote] = useState("");
  const versions = useFlowVersions(projectId, flowId, open);
  const create = useCreateFlowVersion(projectId, flowId);
  const restore = useRestoreFlowVersion(projectId, flowId);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate(note.trim(), { onSuccess: () => setNote("") });
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Versions"
      description="Versions are immutable snapshots of the saved draft. Invalid graphs cannot be versioned."
    >
      <form onSubmit={submit} className="flex items-end gap-2">
        <Field id="version-note" label="Note" className="flex-1">
          <Input
            id="version-note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="What changed?"
          />
        </Field>
        <Button type="submit" disabled={dirty || create.isPending}>
          {create.isPending ? "Creating…" : "Create version"}
        </Button>
      </form>
      {dirty ? (
        <p className="text-xs text-warning">Save your changes before creating a version.</p>
      ) : null}
      {create.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(create.error)}
        </p>
      ) : null}
      {restore.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(restore.error)}
        </p>
      ) : null}

      {versions.isLoading ? <LoadingState label="Loading versions" /> : null}
      {versions.error ? (
        <ErrorState error={versions.error} onRetry={() => void versions.refetch()} />
      ) : null}
      {versions.data?.length === 0 ? (
        <p className="text-sm text-muted-foreground">No versions yet.</p>
      ) : null}
      <ul className="divide-y divide-border rounded-md border border-border">
        {versions.data?.map((v) => (
          <li key={v.id} className="flex items-center gap-3 p-3 text-sm">
            <div className="min-w-0 flex-1">
              <div className="font-medium">
                v{v.version}
                {v.note ? ` · ${v.note}` : ""}
              </div>
              <div className="text-xs text-muted-foreground">
                {formatDateTime(v.created_at)} · {v.graph.nodes.length} nodes
              </div>
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={restore.isPending}
              onClick={() => {
                if (dirty && !window.confirm("Restoring discards unsaved changes. Continue?"))
                  return;
                restore.mutate(v.version, { onSuccess: onRestored });
              }}
            >
              Restore
            </Button>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
