import { Pencil, Plug, Plus, RefreshCw, Server, Trash2, Wrench } from "lucide-react";
import { useState, type FormEvent } from "react";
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
import { Input, Select, Textarea } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { exampleArguments } from "@/features/mcp/toolArguments";
import { JsonView } from "@/features/runs/JsonView";
import {
  useCallMcpTool,
  useCreateMcpServer,
  useDeleteMcpServer,
  useMcpConnection,
  useMcpServers,
  useRefreshMcpTools,
  useUpdateMcpServer,
} from "@/hooks/useMcp";
import { useSecrets } from "@/hooks/useSecrets";
import { formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { JsonObject, McpServer, McpServerCreateInput } from "@/types/api";

const DEFAULT_HEADER_NAME = "Authorization";

function ConnectionSection({ projectId }: { projectId: string }) {
  const connection = useMcpConnection(projectId);
  const desktopText = JSON.stringify(connection.data?.claude_desktop_config ?? {}, null, 2);

  return (
    <section aria-labelledby="mcp-server-heading" className="space-y-3">
      <div>
        <h2 id="mcp-server-heading" className="text-base font-semibold">
          Use RAGForge as an MCP server
        </h2>
        <p className="text-sm text-muted-foreground">
          Connect Claude or any MCP client to search this project's knowledge bases, ask questions
          and invoke deployments. Authenticate with an{" "}
          <Link className="text-primary hover:underline" to={`/projects/${projectId}/api-keys`}>
            API key
          </Link>{" "}
          that has the <code className="font-mono">mcp</code> scope.
        </p>
      </div>
      {connection.isLoading ? <LoadingState label="Loading connection info" /> : null}
      {connection.error ? (
        <ErrorState error={connection.error} onRetry={() => void connection.refetch()} />
      ) : null}
      {connection.data ? (
        <Card className="space-y-4 p-4">
          <div className="space-y-1.5">
            <h3 className="text-sm font-medium">Endpoint (streamable HTTP)</h3>
            <div className="flex items-center gap-2">
              <code
                aria-label="MCP endpoint URL"
                className="min-w-0 flex-1 overflow-x-auto rounded-md border border-border bg-muted px-3 py-1.5 font-mono text-xs whitespace-nowrap"
              >
                {connection.data.url}
              </code>
              <CopyButton value={connection.data.url} label="Copy MCP endpoint URL" />
            </div>
          </div>
          <div className="space-y-1.5">
            <h3 className="text-sm font-medium">Claude Code</h3>
            <CodeBlock label="Claude Code command" code={connection.data.claude_code_command} />
          </div>
          <div className="space-y-1.5">
            <h3 className="text-sm font-medium">Claude Desktop (claude_desktop_config.json)</h3>
            <CodeBlock label="Claude Desktop config" code={desktopText} />
          </div>
        </Card>
      ) : null}
    </section>
  );
}

function ServerDialog({
  open,
  onOpenChange,
  projectId,
  server,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
  server: McpServer | null;
}) {
  const secrets = useSecrets(projectId);
  const create = useCreateMcpServer(projectId);
  const update = useUpdateMcpServer(projectId);
  const mutation = server ? update : create;
  const [name, setName] = useState(server?.name ?? "");
  const [url, setUrl] = useState(server?.url ?? "");
  const [headerName, setHeaderName] = useState(server?.header_name ?? DEFAULT_HEADER_NAME);
  const [credential, setCredential] = useState(server?.headers_credential ?? "");
  const [enabled, setEnabled] = useState(server?.enabled ?? true);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const done = { onSuccess: () => onOpenChange(false) };
    if (server) {
      update.mutate(
        {
          id: server.id,
          input: {
            name: name.trim(),
            url: url.trim(),
            header_name: headerName.trim() || DEFAULT_HEADER_NAME,
            headers_credential: credential || null,
            enabled,
          },
        },
        done,
      );
    } else {
      const input: McpServerCreateInput = { name: name.trim(), url: url.trim() };
      if (credential) {
        input.headers_credential = credential;
        input.header_name = headerName.trim() || DEFAULT_HEADER_NAME;
      }
      create.mutate(input, done);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={server ? `Edit ${server.name}` : "Add MCP server"}
      description="RAGForge connects over streamable HTTP. Credentials are referenced by secret name."
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field id="mcp-name" label="Name">
          <Input
            id="mcp-name"
            required
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoFocus
          />
        </Field>
        <Field id="mcp-url" label="URL" hint="http(s) URL of the server's MCP endpoint.">
          <Input
            id="mcp-url"
            aria-describedby="mcp-url-desc"
            type="url"
            required
            placeholder="https://example.com/mcp"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </Field>
        <Field
          id="mcp-credential"
          label="Auth header secret"
          hint="The secret's value is sent in the header below (e.g. “Bearer …”)."
        >
          <Select
            id="mcp-credential"
            aria-describedby="mcp-credential-desc"
            value={credential}
            onChange={(e) => setCredential(e.target.value)}
          >
            <option value="">No authentication</option>
            {secrets.data?.map((s) => (
              <option key={s.id} value={s.name}>
                {s.name}
              </option>
            ))}
            {credential && !secrets.data?.some((s) => s.name === credential) ? (
              <option value={credential}>{credential} (missing)</option>
            ) : null}
          </Select>
        </Field>
        {credential ? (
          <Field id="mcp-header" label="Header name">
            <Input
              id="mcp-header"
              value={headerName}
              onChange={(e) => setHeaderName(e.target.value)}
            />
          </Field>
        ) : null}
        {server ? (
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
            />
            Enabled (available to agents and MCP Tool nodes)
          </label>
        ) : null}
        {mutation.error ? (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(mutation.error)}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            type="submit"
            disabled={mutation.isPending || name.trim() === "" || url.trim() === ""}
          >
            {mutation.isPending ? "Saving…" : server ? "Save changes" : "Add server"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function TryToolDialog({
  open,
  onOpenChange,
  projectId,
  server,
  initialTool,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
  server: McpServer;
  initialTool: string;
}) {
  const call = useCallMcpTool(projectId, server.id);
  const [tool, setTool] = useState(initialTool);
  const schemaFor = (name: string) => server.tools.find((t) => t.name === name)?.input_schema;
  const [args, setArgs] = useState(() =>
    JSON.stringify(exampleArguments(schemaFor(initialTool)), null, 2),
  );
  const [parseError, setParseError] = useState<string | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    let parsed: unknown;
    try {
      parsed = args.trim() === "" ? {} : JSON.parse(args);
    } catch {
      setParseError("Arguments must be valid JSON.");
      return;
    }
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      setParseError("Arguments must be a JSON object.");
      return;
    }
    setParseError(null);
    call.mutate({ tool, arguments: parsed as JsonObject });
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={`Try a tool on ${server.name}`}
      className="max-w-2xl"
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field id="mcp-try-tool" label="Tool">
          <Select
            id="mcp-try-tool"
            value={tool}
            onChange={(e) => {
              setTool(e.target.value);
              setArgs(JSON.stringify(exampleArguments(schemaFor(e.target.value)), null, 2));
              call.reset();
            }}
          >
            {server.tools.map((t) => (
              <option key={t.name} value={t.name}>
                {t.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="mcp-try-args" label="Arguments (JSON)" error={parseError}>
          <Textarea
            id="mcp-try-args"
            aria-describedby="mcp-try-args-desc"
            aria-invalid={parseError ? true : undefined}
            rows={6}
            className="font-mono text-xs"
            value={args}
            onChange={(e) => setArgs(e.target.value)}
          />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Close
          </Button>
          <Button type="submit" disabled={call.isPending || tool === ""}>
            {call.isPending ? "Calling…" : "Call tool"}
          </Button>
        </div>
      </form>
      {call.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(call.error)}
        </p>
      ) : null}
      {call.data ? (
        <section aria-label="Tool result" className="space-y-1">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            Result
            <Badge tone={call.data.is_error ? "danger" : "success"}>
              {call.data.is_error ? "error" : "ok"}
            </Badge>
          </h3>
          {call.data.content.length === 0 ? (
            <p className="text-sm text-muted-foreground">The tool returned no content.</p>
          ) : null}
          {call.data.content.map((block, i) =>
            block.type === "text" && typeof block.text === "string" ? (
              <pre
                key={i}
                className="max-h-64 overflow-auto rounded-md bg-muted p-2 font-mono text-xs whitespace-pre-wrap"
              >
                {block.text}
              </pre>
            ) : (
              <JsonView key={i} label={`Tool result block ${i + 1}`} value={block} />
            ),
          )}
        </section>
      ) : null}
    </Dialog>
  );
}

function ServerCard({
  projectId,
  server,
  onEdit,
  onDelete,
  onTry,
}: {
  projectId: string;
  server: McpServer;
  onEdit: () => void;
  onDelete: () => void;
  onTry: (tool: string) => void;
}) {
  const refresh = useRefreshMcpTools(projectId);
  return (
    <Card className="space-y-3 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="flex flex-wrap items-center gap-2 font-semibold">
            {server.name}
            <Badge tone={server.enabled ? "success" : "neutral"}>
              {server.enabled ? "enabled" : "disabled"}
            </Badge>
            <Badge>{server.tools.length} tools</Badge>
          </h3>
          <p className="mt-1 truncate font-mono text-xs text-muted-foreground">{server.url}</p>
          <p className="text-xs text-muted-foreground">
            {server.headers_credential
              ? `${server.header_name}: secret ${server.headers_credential}`
              : "No authentication"}{" "}
            · Tools refreshed{" "}
            {server.last_refreshed_at ? formatDateTime(server.last_refreshed_at) : "never"}
          </p>
        </div>
        <div className="flex flex-wrap gap-1">
          <Button
            variant="secondary"
            size="sm"
            disabled={refresh.isPending}
            onClick={() => refresh.mutate(server.id)}
          >
            <RefreshCw aria-hidden className={refresh.isPending ? "animate-spin" : undefined} />
            {refresh.isPending ? "Refreshing…" : "Refresh tools"}
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label={`Edit MCP server ${server.name}`}
            onClick={onEdit}
          >
            <Pencil />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            aria-label={`Delete MCP server ${server.name}`}
            onClick={onDelete}
          >
            <Trash2 />
          </Button>
        </div>
      </div>
      {refresh.error ? (
        <p role="alert" className="text-sm text-danger">
          Refresh failed: {errorMessage(refresh.error)}
        </p>
      ) : null}
      {server.tools.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No tools discovered yet. Use “Refresh tools” to list the server's tools.
        </p>
      ) : (
        <ul
          aria-label={`Tools of ${server.name}`}
          className="divide-y divide-border rounded-md border border-border"
        >
          {server.tools.map((tool) => (
            <li key={tool.name} className="flex items-start gap-3 px-3 py-2">
              <Wrench className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="font-mono text-xs font-medium">{tool.name}</p>
                {tool.description ? (
                  <p className="line-clamp-2 text-xs text-muted-foreground">{tool.description}</p>
                ) : null}
              </div>
              <Button
                variant="ghost"
                size="sm"
                aria-label={`Try tool ${tool.name}`}
                onClick={() => onTry(tool.name)}
              >
                Try
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function ExternalServersSection({ projectId }: { projectId: string }) {
  const servers = useMcpServers(projectId);
  const remove = useDeleteMcpServer(projectId);
  const [editing, setEditing] = useState<{ server: McpServer | null } | null>(null);
  const [deleting, setDeleting] = useState<McpServer | null>(null);
  const [trying, setTrying] = useState<{ server: McpServer; tool: string } | null>(null);

  const addButton = (
    <Button onClick={() => setEditing({ server: null })}>
      <Plus /> Add server
    </Button>
  );

  return (
    <section aria-labelledby="mcp-client-heading" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="mcp-client-heading" className="text-base font-semibold">
            External MCP servers
          </h2>
          <p className="text-sm text-muted-foreground">
            Register MCP servers so Agent and MCP Tool nodes can call their tools.
          </p>
        </div>
        {addButton}
      </div>
      {servers.isLoading ? <LoadingState label="Loading MCP servers" /> : null}
      {servers.error ? (
        <ErrorState error={servers.error} onRetry={() => void servers.refetch()} />
      ) : null}
      {servers.data?.length === 0 ? (
        <EmptyState
          icon={<Server />}
          title="No external MCP servers"
          description="Add a server URL, refresh its tools, then pick it in an Agent node's MCP servers or an MCP Tool node."
          action={addButton}
        />
      ) : null}
      <ul className="space-y-4">
        {servers.data?.map((server) => (
          <li key={server.id}>
            <ServerCard
              projectId={projectId}
              server={server}
              onEdit={() => setEditing({ server })}
              onDelete={() => {
                remove.reset();
                setDeleting(server);
              }}
              onTry={(tool) => setTrying({ server, tool })}
            />
          </li>
        ))}
      </ul>

      {editing ? (
        <ServerDialog
          key={editing.server?.id ?? "new"}
          open
          onOpenChange={(open) => !open && setEditing(null)}
          projectId={projectId}
          server={editing.server}
        />
      ) : null}
      {trying ? (
        <TryToolDialog
          key={`${trying.server.id}-${trying.tool}`}
          open
          onOpenChange={(open) => !open && setTrying(null)}
          projectId={projectId}
          server={trying.server}
          initialTool={trying.tool}
        />
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={`Remove ${deleting?.name ?? "MCP server"}?`}
        description="Agent and MCP Tool nodes that use this server will fail validation until updated."
        confirmLabel="Remove server"
        pending={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })
        }
      />
    </section>
  );
}

/** MCP: connection details for RAGForge-as-server, and the external server registry. */
export function McpPage() {
  const { projectId = "" } = useParams();
  return (
    <div className="mx-auto max-w-5xl space-y-8 p-4 sm:p-6">
      <PageHeader
        title="MCP"
        description="Model Context Protocol: expose this project to AI clients, and give your agents tools from other servers."
        actions={
          <Badge tone="info">
            <Plug className="size-3" aria-hidden /> Streamable HTTP
          </Badge>
        }
      />
      <ConnectionSection projectId={projectId} />
      <ExternalServersSection projectId={projectId} />
    </div>
  );
}
