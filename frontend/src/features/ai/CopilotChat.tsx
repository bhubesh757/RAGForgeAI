import { Send } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { loadChat, saveChat, type ChatState } from "@/features/ai/copilotStorage";
import { ProposalCard } from "@/features/ai/ProposalCard";
import { useCopilot } from "@/hooks/useAi";
import { cn } from "@/lib/cn";
import { errorMessage } from "@/services/http";

const STARTERS = [
  "Build a hybrid search RAG pipeline for my catalog",
  "Create a support triage flow with a router",
  "Deploy my latest flow",
  "Add a secret for my OpenAI key",
];

/** Conversation with the project copilot. */
export function CopilotChat({
  projectId,
  onNavigated,
}: {
  projectId: string;
  onNavigated: () => void;
}) {
  const [chat, setChat] = useState<ChatState>(() => loadChat(projectId));
  const [draft, setDraft] = useState("");
  const copilot = useCopilot(projectId);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => saveChat(projectId, chat), [projectId, chat]);
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [chat.messages.length, copilot.isPending]);

  const send = (text: string, base = chat.messages) => {
    const content = text.trim();
    if (!content || copilot.isPending) return;
    const messages = [...base, { role: "user" as const, content }];
    setChat((c) => ({ ...c, messages }));
    setDraft("");
    copilot.mutate(
      messages.map(({ role, content: c }) => ({ role, content: c })),
      {
        onSuccess: (res) =>
          setChat((c) => ({
            ...c,
            messages: [
              ...c.messages,
              { role: "assistant", content: res.reply, proposals: res.proposals },
            ],
          })),
      },
    );
  };

  const retry = () => {
    const last = chat.messages[chat.messages.length - 1];
    if (last?.role !== "user") return;
    const base = chat.messages.slice(0, -1);
    setChat((c) => ({ ...c, messages: base }));
    send(last.content, base);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(draft);
    }
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
        {chat.messages.length === 0 ? (
          <div className="flex flex-col gap-2">
            <p className="text-sm text-muted-foreground">
              Ask me to build flows, pipelines, knowledge bases or deployments. I propose; you
              decide — nothing runs until you click Apply.
            </p>
            {STARTERS.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => send(s)}
                className="rounded-md border border-border px-3 py-2 text-left text-sm hover:bg-muted"
              >
                {s}
              </button>
            ))}
          </div>
        ) : null}
        <div
          role="log"
          aria-live="polite"
          aria-label="Conversation"
          className="flex flex-col gap-3"
        >
          {chat.messages.map((m, i) => (
            <div
              key={i}
              className={cn("flex flex-col", m.role === "user" ? "items-end" : "items-start")}
            >
              <div
                className={cn(
                  "max-w-[90%] rounded-lg px-3 py-2 text-sm whitespace-pre-wrap",
                  m.role === "user" ? "bg-primary text-primary-foreground" : "bg-muted",
                )}
              >
                {m.content}
              </div>
              {m.proposals?.length ? (
                <div className="w-full max-w-[95%]">
                  {m.proposals.map((p) => (
                    <ProposalCard
                      key={p.id}
                      projectId={projectId}
                      proposal={p}
                      status={chat.statuses[p.id]}
                      onStatus={(s) =>
                        setChat((c) => ({ ...c, statuses: { ...c.statuses, [p.id]: s } }))
                      }
                      onNavigated={onNavigated}
                    />
                  ))}
                </div>
              ) : null}
            </div>
          ))}
        </div>
        {copilot.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Thinking…
          </p>
        ) : null}
        {copilot.error ? (
          <div role="alert" className="flex items-center gap-2 text-sm text-danger">
            <span>{errorMessage(copilot.error)}</span>
            <Button size="sm" variant="secondary" onClick={retry}>
              Retry
            </Button>
          </div>
        ) : null}
        <div ref={endRef} />
      </div>
      <form
        className="flex items-end gap-2 border-t border-border p-3"
        onSubmit={(e) => {
          e.preventDefault();
          send(draft);
        }}
      >
        <Textarea
          aria-label="Message"
          rows={2}
          maxLength={4000}
          placeholder="Ask the copilot… (Enter to send, Shift+Enter for a new line)"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <Button type="submit" disabled={!draft.trim() || copilot.isPending}>
          <Send /> Send
        </Button>
      </form>
    </div>
  );
}
