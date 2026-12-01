import { MessagesSquare, ThumbsDown, ThumbsUp, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { CONVERSATIONS_PAGE_SIZE } from "@/config/constants";
import { PublicCitations } from "@/features/share/PublicCitations";
import { GroundingBadge } from "@/features/trust/GroundingBadge";
import { useConversation, useConversations, useDeleteConversation } from "@/hooks/useShare";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format";
import type { ConversationSummary } from "@/types/share";

function Transcript({
  projectId,
  deploymentId,
  conversationId,
}: {
  projectId: string;
  deploymentId: string;
  conversationId: string;
}) {
  const detail = useConversation(projectId, deploymentId, conversationId);
  if (detail.isLoading) return <LoadingState label="Loading transcript" />;
  if (detail.error)
    return <ErrorState error={detail.error} onRetry={() => void detail.refetch()} />;
  return (
    <ol aria-label="Transcript" className="space-y-3">
      {detail.data?.messages.map((m) => (
        <li key={m.id} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
          <article
            aria-label={m.role === "user" ? "Visitor message" : "Assistant answer"}
            className={cn(
              "max-w-[90%] rounded-lg px-3 py-2 text-sm",
              m.role === "user"
                ? "bg-primary text-primary-foreground"
                : "border border-border bg-surface",
            )}
          >
            <p className="whitespace-pre-wrap">{m.content}</p>
            {m.role === "assistant" ? (
              <>
                <PublicCitations citations={m.citations} />
                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <GroundingBadge grounding={m.grounding} />
                  {m.feedback === 1 ? (
                    <ThumbsUp className="size-3.5 text-success" aria-label="Rated helpful" />
                  ) : null}
                  {m.feedback === -1 ? (
                    <ThumbsDown className="size-3.5 text-danger" aria-label="Rated not helpful" />
                  ) : null}
                  {m.run_id ? (
                    <Link
                      className="text-primary hover:underline"
                      to={`/projects/${projectId}/runs/${m.run_id}`}
                    >
                      View run
                    </Link>
                  ) : null}
                  <span>{formatDateTime(m.created_at)}</span>
                </div>
              </>
            ) : null}
          </article>
        </li>
      ))}
    </ol>
  );
}

/** Stored conversations of one deployment (public chat and API), newest first. */
export function ConversationsPanel({
  projectId,
  deploymentId,
}: {
  projectId: string;
  deploymentId: string;
}) {
  const [offset, setOffset] = useState(0);
  const page = useConversations(projectId, deploymentId, CONVERSATIONS_PAGE_SIZE, offset);
  const remove = useDeleteConversation(projectId, deploymentId);
  const [openId, setOpenId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<ConversationSummary | null>(null);

  if (page.isLoading) return <LoadingState label="Loading conversations" />;
  if (page.error) return <ErrorState error={page.error} onRetry={() => void page.refetch()} />;
  const items = page.data?.items ?? [];
  const total = page.data?.total ?? 0;
  if (items.length === 0 && offset === 0)
    return (
      <EmptyState
        icon={<MessagesSquare />}
        title="No conversations yet"
        description="Chats from the share link, the widget and the /chat API appear here with their sources and runs."
      />
    );

  return (
    <div className="space-y-3">
      <ul className="divide-y divide-border rounded-md border border-border">
        {items.map((c) => {
          const open = openId === c.id;
          return (
            <li key={c.id} className="p-3">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  aria-expanded={open}
                  className="min-w-0 flex-1 text-left"
                  onClick={() => setOpenId(open ? null : c.id)}
                >
                  <span className="block truncate text-sm font-medium">
                    {c.preview || "(empty conversation)"}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {c.message_count} messages · last {formatDateTime(c.last_message_at)}
                    {c.external_user ? ` · ${c.external_user}` : ""}
                  </span>
                </button>
                <Badge tone={c.channel === "share" ? "info" : "neutral"}>
                  {c.channel === "share" ? "public chat" : "API"}
                </Badge>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Delete conversation ${c.preview || c.id}`}
                  onClick={() => {
                    remove.reset();
                    setDeleting(c);
                  }}
                >
                  <Trash2 />
                </Button>
              </div>
              {open ? (
                <div className="mt-3">
                  <Transcript
                    projectId={projectId}
                    deploymentId={deploymentId}
                    conversationId={c.id}
                  />
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
      {total > CONVERSATIONS_PAGE_SIZE ? (
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>
            {offset + 1}–{Math.min(offset + CONVERSATIONS_PAGE_SIZE, total)} of {total}
          </span>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={offset === 0}
              onClick={() => setOffset((o) => Math.max(0, o - CONVERSATIONS_PAGE_SIZE))}
            >
              Newer
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={offset + CONVERSATIONS_PAGE_SIZE >= total}
              onClick={() => setOffset((o) => o + CONVERSATIONS_PAGE_SIZE)}
            >
              Older
            </Button>
          </div>
        </div>
      ) : null}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Delete this conversation?"
        description="The transcript is removed permanently. Its runs stay in Runs."
        confirmLabel="Delete conversation"
        pending={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => {
              if (openId === deleting.id) setOpenId(null);
              setDeleting(null);
            },
          })
        }
      />
    </div>
  );
}
