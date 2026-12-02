import { Search, ThumbsDown, ThumbsUp } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SourceUrlLink } from "@/features/sources/SourceUrlLink";
import { GroundingBadge } from "@/features/trust/GroundingBadge";
import { cn } from "@/lib/cn";
import { formatScore } from "@/lib/format";
import type { FeedbackRating, PlaygroundMessage } from "@/types/api";

interface MessageItemProps {
  message: PlaygroundMessage;
  inspecting: boolean;
  feedbackPending: boolean;
  onFeedback: (rating: FeedbackRating) => void;
  onInspect: () => void;
}

/** One conversation turn; assistant turns show citations, feedback and an inspect action. */
export function MessageItem({
  message,
  inspecting,
  feedbackPending,
  onFeedback,
  onInspect,
}: MessageItemProps) {
  const isUser = message.role === "user";
  // Clicking the active rating again clears it (rating null).
  const toggle = (rating: 1 | -1) => onFeedback(message.feedback === rating ? null : rating);

  return (
    <li className={cn("flex", isUser ? "justify-end" : "justify-start")}>
      <article
        aria-label={isUser ? "Your question" : "Assistant answer"}
        className={cn(
          "max-w-[85%] rounded-lg px-4 py-3 text-sm",
          isUser ? "bg-primary text-primary-foreground" : "border border-border bg-surface",
          inspecting && "ring-2 ring-primary/40",
        )}
      >
        {message.status === "pending" ? (
          <StatusBadge status="pending" />
        ) : (
          <p className="whitespace-pre-wrap">{message.content}</p>
        )}
        {!isUser && message.status === "failed" ? (
          <p className="mt-2 text-xs text-danger">The run failed. Inspect it for details.</p>
        ) : null}

        {!isUser && message.citations.length > 0 ? (
          <section aria-label="Sources" className="mt-3 border-t border-border pt-2">
            <h4 className="mb-1 text-xs font-semibold text-muted-foreground">Sources</h4>
            <ol className="space-y-1.5">
              {message.citations.map((c) => (
                <li key={`${c.label}-${c.chunk_id}`} className="text-xs">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge tone="info">[{c.label}]</Badge>
                    <span className="font-medium">{c.document_name}</span>
                    <span className="text-muted-foreground">
                      chunk {c.chunk_index} · score {formatScore(c.score)}
                    </span>
                  </div>
                  <p className="mt-0.5 line-clamp-3 text-muted-foreground">{c.excerpt}</p>
                  <SourceUrlLink url={c.source_url} />
                </li>
              ))}
            </ol>
          </section>
        ) : null}

        {!isUser && message.status !== "pending" ? (
          <div className="mt-2 flex flex-wrap items-center gap-1">
            {message.status === "complete" ? (
              <GroundingBadge grounding={message.grounding} />
            ) : null}
            <Button
              variant="ghost"
              size="icon"
              aria-label="Helpful"
              aria-pressed={message.feedback === 1}
              disabled={feedbackPending}
              className={cn(message.feedback === 1 && "text-success")}
              onClick={() => toggle(1)}
            >
              <ThumbsUp />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Not helpful"
              aria-pressed={message.feedback === -1}
              disabled={feedbackPending}
              className={cn(message.feedback === -1 && "text-danger")}
              onClick={() => toggle(-1)}
            >
              <ThumbsDown />
            </Button>
            {message.run_id ? (
              <Button
                variant="ghost"
                size="sm"
                className="ml-auto"
                onClick={onInspect}
                aria-pressed={inspecting}
              >
                <Search /> Inspect
              </Button>
            ) : null}
          </div>
        ) : null}
      </article>
    </li>
  );
}
