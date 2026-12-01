import { Globe, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { WEB_SOURCE_DEFAULT_PAGES, WEB_SOURCE_MAX_PAGES } from "@/config/constants";
import { validateSourceForm } from "@/features/sources/sourceForm";
import { safeHttpUrl } from "@/features/trust/safeUrl";
import { useCreateSource, useDeleteSource, useSources, useSyncSource } from "@/hooks/useSources";
import { formatDateTime } from "@/lib/format";
import { errorMessage } from "@/services/http";
import type { KbSource, SyncReport, WebSourceKind, WebSourceStatus } from "@/types/sources";

const KIND_LABELS: Record<WebSourceKind, { label: string; hint: string }> = {
  page: { label: "Single page", hint: "Import just this URL." },
  sitemap: { label: "Sitemap", hint: "A sitemap.xml URL; pages on the same site are imported." },
  crawl: {
    label: "Pages under this path",
    hint: "Follows links on the same site that start with this URL's path (2 levels deep).",
  },
};

const STATUS_TONES: Record<WebSourceStatus, BadgeTone> = {
  idle: "success",
  syncing: "info",
  failed: "danger",
};

const STATUS_LABELS: Record<WebSourceStatus, string> = {
  idle: "synced",
  syncing: "syncing",
  failed: "failed",
};

function reportText(report: SyncReport): string {
  const parts = [
    `${report.added} added`,
    `${report.updated} updated`,
    `${report.unchanged} unchanged`,
    `${report.removed} removed`,
  ];
  if (report.failed > 0) parts.push(`${report.failed} failed`);
  return parts.join(", ");
}

function AddSourceDialog({
  open,
  onOpenChange,
  projectId,
  kbId,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string;
  kbId: string;
}) {
  const create = useCreateSource(projectId, kbId);
  const [url, setUrl] = useState("");
  const [kind, setKind] = useState<WebSourceKind>("page");
  const [maxPages, setMaxPages] = useState(String(WEB_SOURCE_DEFAULT_PAGES));
  const [formError, setFormError] = useState<string | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const error = validateSourceForm(url, maxPages);
    setFormError(error);
    if (error) return;
    create.mutate(
      {
        kind,
        url: url.trim(),
        ...(kind === "page" ? {} : { max_pages: Number(maxPages) }),
      },
      { onSuccess: () => onOpenChange(false) },
    );
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Add website"
      description="Import public web pages into this knowledge base. Only the page text is stored."
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field id="source-url" label="URL" error={formError}>
          <Input
            id="source-url"
            type="url"
            inputMode="url"
            required
            placeholder="https://docs.example.com/guide/"
            aria-describedby="source-url-desc"
            aria-invalid={formError ? true : undefined}
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </Field>
        <Field id="source-kind" label="What to import" hint={KIND_LABELS[kind].hint}>
          <Select
            id="source-kind"
            aria-describedby="source-kind-desc"
            value={kind}
            onChange={(e) => setKind(e.target.value as WebSourceKind)}
          >
            {(Object.keys(KIND_LABELS) as WebSourceKind[]).map((k) => (
              <option key={k} value={k}>
                {KIND_LABELS[k].label}
              </option>
            ))}
          </Select>
        </Field>
        {kind !== "page" ? (
          <Field
            id="source-max-pages"
            label="Max pages"
            hint={`Up to ${WEB_SOURCE_MAX_PAGES} pages, fetched one at a time.`}
          >
            <Input
              id="source-max-pages"
              inputMode="numeric"
              aria-describedby="source-max-pages-desc"
              value={maxPages}
              onChange={(e) => setMaxPages(e.target.value)}
            />
          </Field>
        ) : null}
        <p className="text-xs text-muted-foreground">
          RAGForge respects robots.txt and only fetches public addresses. Pages that need JavaScript
          to show their text import as empty.
        </p>
        {create.error ? (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(create.error)}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" disabled={create.isPending || url.trim() === ""}>
            {create.isPending ? "Adding…" : "Import"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function SourceRow({
  source,
  onSync,
  onDelete,
  syncing,
}: {
  source: KbSource;
  onSync: () => void;
  onDelete: () => void;
  syncing: boolean;
}) {
  const href = safeHttpUrl(source.url);
  return (
    <li className="flex flex-col gap-2 p-4 sm:flex-row sm:items-start sm:justify-between">
      <div className="min-w-0 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={STATUS_TONES[source.status]}>{STATUS_LABELS[source.status]}</Badge>
          <Badge>{KIND_LABELS[source.kind].label}</Badge>
          <span className="text-xs text-muted-foreground">{source.page_count} pages</span>
        </div>
        {href ? (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="block text-sm font-medium break-all text-primary hover:underline"
          >
            {source.url}
          </a>
        ) : (
          <span className="block text-sm font-medium break-all">{source.url}</span>
        )}
        <p className="text-xs text-muted-foreground">
          {source.last_synced_at
            ? `Last synced ${formatDateTime(source.last_synced_at)}`
            : "Not synced yet"}
          {source.last_report ? ` · ${reportText(source.last_report)}` : ""}
        </p>
        {source.last_error ? (
          <p role="alert" className="text-xs text-danger">
            {source.last_error.message}
          </p>
        ) : null}
      </div>
      <div className="flex shrink-0 gap-2">
        <Button
          variant="secondary"
          size="sm"
          disabled={syncing || source.status === "syncing"}
          onClick={onSync}
          aria-label={`Sync ${source.url} now`}
        >
          <RefreshCw aria-hidden /> Sync now
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={onDelete}
          aria-label={`Delete source ${source.url}`}
        >
          <Trash2 aria-hidden /> Delete
        </Button>
      </div>
    </li>
  );
}

/** Website sources of a knowledge base: add, sync status, re-sync and delete (Contract S). */
export function SourcesPanel({ projectId, kbId }: { projectId: string; kbId: string }) {
  const sources = useSources(projectId, kbId);
  const sync = useSyncSource(projectId, kbId);
  const remove = useDeleteSource(projectId, kbId);
  const [addOpen, setAddOpen] = useState(false);
  const [deleting, setDeleting] = useState<KbSource | null>(null);

  const addButton = (
    <Button size="sm" onClick={() => setAddOpen(true)}>
      <Plus aria-hidden /> Add website
    </Button>
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          Import pages from a website. Sync again any time: unchanged pages are skipped, changed
          pages are re-indexed and removed pages are deleted.
        </p>
        {sources.data && sources.data.length > 0 ? addButton : null}
      </div>
      {sync.error ? (
        <p role="alert" className="text-sm text-danger">
          {errorMessage(sync.error)}
        </p>
      ) : null}
      {sources.isLoading ? <LoadingState label="Loading sources" /> : null}
      {sources.error ? (
        <ErrorState error={sources.error} onRetry={() => void sources.refetch()} />
      ) : null}
      {sources.data?.length === 0 ? (
        <EmptyState
          icon={<Globe />}
          title="No website sources"
          description="Point RAGForge at your docs or help center and ask questions about it, with citations that link back to each page."
          action={addButton}
        />
      ) : null}
      {sources.data && sources.data.length > 0 ? (
        <Card>
          <ul aria-label="Website sources" className="divide-y divide-border">
            {sources.data.map((source) => (
              <SourceRow
                key={source.id}
                source={source}
                syncing={sync.isPending && sync.variables === source.id}
                onSync={() => sync.mutate(source.id)}
                onDelete={() => {
                  remove.reset();
                  setDeleting(source);
                }}
              />
            ))}
          </ul>
        </Card>
      ) : null}
      {addOpen ? (
        <AddSourceDialog open onOpenChange={setAddOpen} projectId={projectId} kbId={kbId} />
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete this website source?"
        description="Every page imported from it is removed from the knowledge base, with its chunks."
        confirmLabel="Delete source"
        pending={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })
        }
      />
    </div>
  );
}
