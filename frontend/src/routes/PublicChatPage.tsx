import { Bot, MessageSquarePlus, Send, ThumbsDown, ThumbsUp } from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { useParams, useSearchParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { ErrorState, Spinner } from "@/components/ui/states";
import { HEX_COLOR_PATTERN, PUBLIC_CHAT_MAX_MESSAGE_CHARS } from "@/config/constants";
import { usePublicChat, type ChatItem } from "@/features/publicChat/usePublicChat";
import { PublicCitations } from "@/features/share/PublicCitations";
import { GroundingBadge } from "@/features/trust/GroundingBadge";
import { cn } from "@/lib/cn";

function Unavailable() {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-background p-4">
      <div className="max-w-sm text-center">
        <Bot className="mx-auto mb-3 size-8 text-muted-foreground" aria-hidden />
        <h1 className="text-lg font-semibold">This chat isn't available</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          The link may have been turned off or replaced by its owner.
        </p>
      </div>
    </main>
  );
}

function AssistantMessage({ item, onRate }: { item: ChatItem; onRate: (rating: 1 | -1) => void }) {
  return (
    <article
      aria-label="Assistant answer"
      className="max-w-[90%] rounded-lg border border-border bg-surface px-3 py-2 text-sm"
    >
      {/* Plain text only: React escapes it, so answers can never inject markup. */}
      <p className={cn("whitespace-pre-wrap", item.failed && "text-danger")}>{item.content}</p>
      <PublicCitations citations={item.citations} />
      {!item.failed && !item.id.startsWith("local-") ? (
        <div className="mt-2 flex flex-wrap items-center gap-1">
          <GroundingBadge grounding={item.grounding} />
          {item.demo ? (
            <Badge
              tone="warning"
              title="No LLM key is configured, so this answer was assembled from retrieved text by the local demo model."
            >
              Demo model
            </Badge>
          ) : null}
          <span className="ml-auto flex gap-1">
            <Button
              variant="ghost"
              size="icon"
              aria-label="Helpful"
              aria-pressed={item.feedback === 1}
              className={cn(item.feedback === 1 && "text-success")}
              onClick={() => onRate(1)}
            >
              <ThumbsUp />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Not helpful"
              aria-pressed={item.feedback === -1}
              className={cn(item.feedback === -1 && "text-danger")}
              onClick={() => onRate(-1)}
            >
              <ThumbsDown />
            </Button>
          </span>
        </div>
      ) : null}
    </article>
  );
}

/**
 * Public, logged-out chat for a shared deployment (`/c/:publicId`). With `?embed=1` it renders
 * compactly for the website widget's iframe. Answers are plain text with numbered sources.
 */
export function PublicChatPage() {
  const { publicId = "" } = useParams();
  const [params] = useSearchParams();
  const embed = params.get("embed") === "1";
  const chat = usePublicChat(publicId);
  const [text, setText] = useState("");
  const listEnd = useRef<HTMLLIElement>(null);
  const config = chat.config.data;

  useEffect(() => {
    if (config?.title) document.title = config.title;
  }, [config?.title]);

  useEffect(() => {
    listEnd.current?.scrollIntoView?.({ block: "end" });
  }, [chat.messages.length, chat.pending]);

  if (chat.unavailable) return <Unavailable />;

  const accent =
    config && HEX_COLOR_PATTERN.test(config.accent_color) ? config.accent_color : undefined;
  const accentStyle: CSSProperties | undefined = accent
    ? { backgroundColor: accent, color: "#ffffff" }
    : undefined;

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    const message = text.trim();
    if (!message) return;
    setText("");
    const ok = await chat.send(message);
    if (!ok) setText(message);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submit();
    }
  };

  return (
    <div className={cn("flex h-dvh flex-col bg-background text-foreground", !embed && "sm:p-4")}>
      <div
        className={cn(
          "mx-auto flex min-h-0 w-full flex-1 flex-col overflow-hidden bg-surface",
          !embed && "max-w-2xl sm:rounded-xl sm:border sm:border-border sm:shadow-sm",
        )}
      >
        <header
          className="flex items-center gap-2 bg-primary px-4 py-3 text-primary-foreground"
          style={accentStyle}
        >
          <Bot className="size-5 shrink-0" aria-hidden />
          <h1 className="min-w-0 flex-1 truncate text-base font-semibold">
            {config?.title ?? "Assistant"}
          </h1>
          {chat.messages.length > 0 ? (
            <button
              type="button"
              onClick={chat.newChat}
              disabled={chat.pending}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium hover:bg-white/15 disabled:opacity-50"
            >
              <MessageSquarePlus className="size-3.5" aria-hidden /> New chat
            </button>
          ) : null}
        </header>

        <main className="min-h-0 flex-1 overflow-y-auto p-4">
          {chat.config.isLoading ? <Spinner label="Connecting to the assistant…" /> : null}
          {chat.config.error && !chat.unavailable ? (
            <ErrorState error={chat.config.error} onRetry={() => void chat.config.refetch()} />
          ) : null}
          {config && chat.messages.length === 0 ? (
            <div className="space-y-3">
              {config.welcome_message ? (
                <p className="rounded-lg border border-border bg-muted/50 px-3 py-2 text-sm whitespace-pre-wrap">
                  {config.welcome_message}
                </p>
              ) : null}
              {config.starter_questions.length > 0 ? (
                <ul aria-label="Suggested questions" className="flex flex-wrap gap-2">
                  {config.starter_questions.map((q) => (
                    <li key={q}>
                      <button
                        type="button"
                        disabled={chat.pending}
                        onClick={() => void chat.send(q)}
                        className="rounded-full border border-border px-3 py-1 text-left text-xs hover:bg-muted"
                      >
                        {q}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}
          <ol aria-label="Conversation" aria-live="polite" className="mt-3 space-y-3">
            {chat.messages.map((item) => (
              <li
                key={item.id}
                className={cn("flex", item.role === "user" ? "justify-end" : "justify-start")}
              >
                {item.role === "user" ? (
                  <article
                    aria-label="Your message"
                    className="max-w-[85%] rounded-lg bg-primary px-3 py-2 text-sm whitespace-pre-wrap text-primary-foreground"
                    style={accentStyle}
                  >
                    {item.content}
                  </article>
                ) : (
                  <AssistantMessage item={item} onRate={(r) => void chat.rate(item.id, r)} />
                )}
              </li>
            ))}
            {chat.pending ? (
              <li>
                <Spinner
                  label={
                    chat.wakingUp
                      ? "Waking up the server… this can take up to a minute."
                      : "Thinking…"
                  }
                />
              </li>
            ) : null}
            <li ref={listEnd} aria-hidden />
          </ol>
        </main>

        {chat.notice ? (
          <p role="alert" className="border-t border-border bg-warning/10 px-4 py-2 text-xs">
            {chat.notice}
          </p>
        ) : null}
        <form
          onSubmit={(e) => void submit(e)}
          className="flex items-end gap-2 border-t border-border p-3"
        >
          <Textarea
            aria-label="Message"
            rows={1}
            maxLength={PUBLIC_CHAT_MAX_MESSAGE_CHARS}
            className="min-h-10 flex-1 resize-none"
            placeholder="Ask a question"
            value={text}
            disabled={!config}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
          />
          <Button
            type="submit"
            aria-label="Send"
            disabled={!config || chat.pending || text.trim() === ""}
            style={accentStyle}
          >
            <Send />
          </Button>
        </form>
        <p className="pb-2 text-center text-[11px] text-muted-foreground">
          Powered by RAGForge · Answers can be wrong; check the sources.
        </p>
      </div>
    </div>
  );
}
