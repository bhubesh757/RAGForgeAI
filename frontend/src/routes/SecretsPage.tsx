import { KeyRound, Pencil, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { SECRET_NAME_PATTERN } from "@/config/constants";
import { useCreateSecret, useDeleteSecret, useSecrets, useUpdateSecret } from "@/hooks/useSecrets";
import { formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { Secret } from "@/types/api";

interface SecretDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** When set, the dialog edits this secret (name is fixed, value optional). */
  secret: Secret | null;
  pending: boolean;
  error: unknown;
  onSubmit: (values: { name: string; value: string; description: string }) => void;
}

function SecretDialog({ open, onOpenChange, secret, pending, error, onSubmit }: SecretDialogProps) {
  const editing = secret !== null;
  const [name, setName] = useState(secret?.name ?? "");
  const [value, setValue] = useState("");
  const [description, setDescription] = useState(secret?.description ?? "");
  const nameInvalid = !editing && name !== "" && !SECRET_NAME_PATTERN.test(name);
  const canSubmit = editing
    ? value !== "" || description !== (secret?.description ?? "")
    : SECRET_NAME_PATTERN.test(name) && value !== "";

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (canSubmit) onSubmit({ name, value, description: description.trim() });
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={editing ? `Edit ${secret.name}` : "New secret"}
      description="Values are encrypted at rest and never shown again after saving."
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field
          id="secret-name"
          label="Name"
          hint={editing ? "Names cannot be changed." : "Uppercase letters, digits and underscores."}
          error={nameInvalid ? "Use A–Z, 0–9 and _, starting with a letter (max 64)." : null}
        >
          <Input
            id="secret-name"
            aria-describedby="secret-name-desc"
            aria-invalid={nameInvalid || undefined}
            required
            disabled={editing}
            autoComplete="off"
            spellCheck={false}
            className="font-mono"
            placeholder="GEMINI_API_KEY"
            value={name}
            onChange={(e) => setName(e.target.value.toUpperCase())}
            autoFocus={!editing}
          />
        </Field>
        <Field
          id="secret-value"
          label={editing ? "New value" : "Value"}
          hint={editing ? "Leave blank to keep the current value." : "Write-only."}
        >
          <Input
            id="secret-value"
            aria-describedby="secret-value-desc"
            type="password"
            autoComplete="new-password"
            required={!editing}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            autoFocus={editing}
          />
        </Field>
        <Field id="secret-description" label="Description">
          <Textarea
            id="secret-description"
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>
        {error ? (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(error)}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" disabled={pending || !canSubmit}>
            {pending ? "Saving…" : editing ? "Save changes" : "Create secret"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** Project secrets: encrypted, write-only values referenced by name (e.g. provider keys). */
export function SecretsPage() {
  const { projectId = "" } = useParams();
  const secrets = useSecrets(projectId);
  const create = useCreateSecret(projectId);
  const update = useUpdateSecret(projectId);
  const remove = useDeleteSecret(projectId);
  const [dialog, setDialog] = useState<{ secret: Secret | null } | null>(null);
  const [deleting, setDeleting] = useState<Secret | null>(null);

  const openCreate = () => {
    create.reset();
    setDialog({ secret: null });
  };
  const createButton = (
    <Button onClick={openCreate}>
      <Plus /> New secret
    </Button>
  );
  const editing = dialog?.secret ?? null;
  const mutation = editing ? update : create;

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6">
      <PageHeader
        title="Secrets"
        description="Encrypted, project-scoped values shared by the project, such as MCP server auth headers. Personal LLM provider keys live under My API keys in the account menu."
        actions={createButton}
      />
      {secrets.isLoading ? <LoadingState label="Loading secrets" /> : null}
      {secrets.error ? (
        <ErrorState error={secrets.error} onRetry={() => void secrets.refetch()} />
      ) : null}
      {secrets.data?.length === 0 ? (
        <EmptyState
          icon={<KeyRound />}
          title="No secrets yet"
          description="Store credentials for external MCP servers and other shared integrations. To use your own LLM key, add it under My API keys."
          action={createButton}
        />
      ) : null}
      {secrets.data && secrets.data.length > 0 ? (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr className="border-b border-border">
                <th className="px-4 py-2 font-medium">Name</th>
                <th className="px-4 py-2 font-medium">Value</th>
                <th className="px-4 py-2 font-medium">Description</th>
                <th className="px-4 py-2 font-medium">Last used</th>
                <th className="px-4 py-2 font-medium">Updated</th>
                <th className="px-4 py-2">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {secrets.data.map((secret) => (
                <tr key={secret.id} className="border-b border-border last:border-0">
                  <td className="px-4 py-2 font-mono text-xs font-medium">{secret.name}</td>
                  <td className="px-4 py-2 font-mono text-xs text-muted-foreground">
                    {secret.preview || "••••••••"}
                  </td>
                  <td className="max-w-64 truncate px-4 py-2 text-muted-foreground">
                    {secret.description || "—"}
                  </td>
                  <td className="px-4 py-2 text-xs text-muted-foreground">
                    {secret.last_used_at ? formatDateTime(secret.last_used_at) : "Never"}
                  </td>
                  <td className="px-4 py-2 text-xs text-muted-foreground">
                    {formatDateTime(secret.updated_at)}
                  </td>
                  <td className="px-4 py-2">
                    <div className="flex justify-end gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Edit secret ${secret.name}`}
                        onClick={() => {
                          update.reset();
                          setDialog({ secret });
                        }}
                      >
                        <Pencil />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Delete secret ${secret.name}`}
                        onClick={() => {
                          remove.reset();
                          setDeleting(secret);
                        }}
                      >
                        <Trash2 />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ) : null}

      {dialog ? (
        <SecretDialog
          key={editing?.id ?? "new"}
          open
          onOpenChange={(open) => !open && setDialog(null)}
          secret={editing}
          pending={mutation.isPending}
          error={mutation.error}
          onSubmit={({ name, value, description }) => {
            const done = { onSuccess: () => setDialog(null) };
            if (editing) {
              update.mutate(
                {
                  id: editing.id,
                  input: {
                    ...(value ? { value } : {}),
                    ...(description !== editing.description ? { description } : {}),
                  },
                },
                done,
              );
            } else {
              create.mutate({ name, value, ...(description ? { description } : {}) }, done);
            }
          }}
        />
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={`Delete ${deleting?.name ?? "secret"}?`}
        description="Nodes, providers and MCP servers that reference this name will stop working until a secret with the same name is created again."
        confirmLabel="Delete secret"
        pending={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })
        }
      />
    </div>
  );
}
