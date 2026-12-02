import { AlertTriangle, KeySquare, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CopyButton } from "@/components/CopyButton";
import { PageHeader } from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { API_KEY_SCOPES } from "@/config/constants";
import { RateLimitDialog } from "@/features/apiKeys/RateLimitDialog";
import { useApiKeys, useCreateApiKey, useRevokeApiKey } from "@/hooks/useApiKeys";
import { formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { ApiKey, ApiKeyScope } from "@/types/api";

const SCOPE_HINTS: Record<ApiKeyScope, string> = {
  invoke: "Call deployment endpoints",
  mcp: "Connect MCP clients to this project",
};

function CreateKeyDialog({
  open,
  onOpenChange,
  projectId,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
}) {
  const create = useCreateApiKey(projectId);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<ApiKeyScope[]>([...API_KEY_SCOPES]);
  // The token lives only in this component's state; it is gone once the dialog closes.
  const [token, setToken] = useState<string | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate({ name: name.trim(), scopes }, { onSuccess: (result) => setToken(result.token) });
  };

  const toggleScope = (scope: ApiKeyScope, checked: boolean) =>
    setScopes((current) => (checked ? [...current, scope] : current.filter((s) => s !== scope)));

  if (token) {
    return (
      <Dialog open={open} onOpenChange={onOpenChange} title="API key created">
        <div
          role="alert"
          className="flex gap-2 rounded-md border border-warning/40 bg-warning/10 p-3 text-sm"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
          <p>Copy this key now. For your security it will not be shown again.</p>
        </div>
        <div className="flex items-center gap-2">
          <code
            aria-label="New API key"
            className="min-w-0 flex-1 overflow-x-auto rounded-md border border-border bg-muted px-3 py-2 font-mono text-xs whitespace-nowrap"
          >
            {token}
          </code>
          <CopyButton value={token} label="Copy API key" />
        </div>
        <div className="flex justify-end">
          <Button onClick={() => onOpenChange(false)}>Done</Button>
        </div>
      </Dialog>
    );
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="New API key">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field id="api-key-name" label="Name" hint="Where the key is used, e.g. “CI pipeline”.">
          <Input
            id="api-key-name"
            aria-describedby="api-key-name-desc"
            required
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoFocus
          />
        </Field>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium">Scopes</legend>
          {API_KEY_SCOPES.map((scope) => (
            <label key={scope} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4 accent-primary"
                checked={scopes.includes(scope)}
                onChange={(e) => toggleScope(scope, e.target.checked)}
              />
              <span className="font-mono text-xs">{scope}</span>
              <span className="text-muted-foreground">— {SCOPE_HINTS[scope]}</span>
            </label>
          ))}
        </fieldset>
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
            disabled={create.isPending || name.trim() === "" || scopes.length === 0}
          >
            {create.isPending ? "Creating…" : "Create key"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** Project API keys for deployments and the MCP endpoint; tokens are shown once. */
export function ApiKeysPage() {
  const { projectId = "" } = useParams();
  const keys = useApiKeys(projectId);
  const revoke = useRevokeApiKey(projectId);
  const [createOpen, setCreateOpen] = useState(false);
  const [revoking, setRevoking] = useState<ApiKey | null>(null);
  const [limiting, setLimiting] = useState<ApiKey | null>(null);

  const createButton = (
    <Button onClick={() => setCreateOpen(true)}>
      <Plus /> New API key
    </Button>
  );

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6">
      <PageHeader
        title="API keys"
        description="Keys authenticate calls to deployed flows and to this project's MCP server. Only a hash is stored."
        actions={createButton}
      />
      {keys.isLoading ? <LoadingState label="Loading API keys" /> : null}
      {keys.error ? <ErrorState error={keys.error} onRetry={() => void keys.refetch()} /> : null}
      {keys.data?.length === 0 ? (
        <EmptyState
          icon={<KeySquare />}
          title="No API keys yet"
          description="Create a key to invoke deployments over HTTP or to connect Claude and other MCP clients."
          action={createButton}
        />
      ) : null}
      {keys.data && keys.data.length > 0 ? (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr className="border-b border-border">
                <th className="px-4 py-2 font-medium">Name</th>
                <th className="px-4 py-2 font-medium">Key</th>
                <th className="px-4 py-2 font-medium">Scopes</th>
                <th className="px-4 py-2 font-medium">Created</th>
                <th className="px-4 py-2 font-medium">Last used</th>
                <th className="px-4 py-2 font-medium">Rate limit</th>
                <th className="px-4 py-2">
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {keys.data.map((key) => (
                <tr key={key.id} className="border-b border-border last:border-0">
                  <td className="px-4 py-2 font-medium">{key.name}</td>
                  <td className="px-4 py-2 font-mono text-xs text-muted-foreground">
                    {key.prefix}…
                  </td>
                  <td className="px-4 py-2">
                    <span className="flex flex-wrap gap-1">
                      {key.scopes.map((scope) => (
                        <Badge key={scope}>{scope}</Badge>
                      ))}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-xs text-muted-foreground">
                    {formatDateTime(key.created_at)}
                  </td>
                  <td className="px-4 py-2 text-xs text-muted-foreground">
                    {key.last_used_at ? formatDateTime(key.last_used_at) : "Never"}
                  </td>
                  <td className="px-4 py-2 text-xs">
                    {key.revoked_at ? (
                      <span className="text-muted-foreground">—</span>
                    ) : (
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Edit rate limit for ${key.name}`}
                        onClick={() => setLimiting(key)}
                      >
                        {key.rate_limit_per_minute ? `${key.rate_limit_per_minute}/min` : "Default"}
                      </Button>
                    )}
                  </td>
                  <td className="px-4 py-2 text-right">
                    {key.revoked_at ? (
                      <Badge tone="danger">Revoked</Badge>
                    ) : (
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Revoke API key ${key.name}`}
                        onClick={() => {
                          revoke.reset();
                          setRevoking(key);
                        }}
                      >
                        Revoke
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ) : null}

      {limiting ? (
        <RateLimitDialog
          projectId={projectId}
          apiKey={limiting}
          onOpenChange={(open) => !open && setLimiting(null)}
        />
      ) : null}
      {createOpen ? (
        <CreateKeyDialog open onOpenChange={setCreateOpen} projectId={projectId} />
      ) : null}
      <ConfirmDialog
        open={revoking !== null}
        onOpenChange={(open) => !open && setRevoking(null)}
        title={`Revoke ${revoking?.name ?? "API key"}?`}
        description="Clients using this key will immediately get 401 errors. This cannot be undone."
        confirmLabel="Revoke key"
        pending={revoke.isPending}
        error={revoke.error}
        onConfirm={() =>
          revoking && revoke.mutate(revoking.id, { onSuccess: () => setRevoking(null) })
        }
      />
    </div>
  );
}
