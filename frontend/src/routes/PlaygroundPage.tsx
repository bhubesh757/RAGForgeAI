import { useQueryClient } from "@tanstack/react-query";
import { Eraser, MessageSquarePlus, Send, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { PLAYGROUND_STARTER_QUESTIONS } from "@/config/constants";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  INITIAL_PLAYGROUND_FORM,
  toPlaygroundConfig,
  type PlaygroundFormState,
} from "@/features/playground/configForm";
import { MessageItem } from "@/features/playground/MessageItem";
import { PlaygroundConfigPanel } from "@/features/playground/PlaygroundConfigPanel";
import { RunInspector } from "@/features/playground/RunInspector";
import { LlmModeBanner } from "@/features/trust/LlmModeBanner";
import { isTerminalRunStatus } from "@/features/runs/runTrace";
import { queryKeys } from "@/hooks/queryKeys";
import { useLlmProviders, useProjectProviders } from "@/hooks/useCatalog";
import { useKnowledgeBases } from "@/hooks/useKnowledgeBases";
import {
  useAsk,
  useClearSession,
  useCreateSession,
  useDeleteSession,
  useFeedback,
  useMessages,
  useSessions,
} from "@/hooks/usePlayground";
import { useLiveRunTrace } from "@/hooks/useRuns";
import { useSecrets } from "@/hooks/useSecrets";
import { cn } from "@/lib/cn";
import { errorMessage } from "@/services/http";

/** RAG playground: sessions, configurable questions, cited answers, feedback and run inspection. */
export function PlaygroundPage() {
  const { projectId = "" } = useParams();
  const queryClient = useQueryClient();
  const sessions = useSessions(projectId);
  const knowledgeBases = useKnowledgeBases(projectId);
  const llmProviders = useLlmProviders();
  const projectProviders = useProjectProviders(projectId);
  const secrets = useSecrets(projectId);
  const createSession = useCreateSession(projectId);
  const deleteSession = useDeleteSession(projectId);

  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(null);
  const sessionId = selectedSessionId ?? sessions.data?.[0]?.id ?? null;
  const messages = useMessages(projectId, sessionId);
  const ask = useAsk(projectId);
  const feedback = useFeedback(projectId, sessionId ?? "");
  const clear = useClearSession(projectId, sessionId ?? "");

  const [form, setForm] = useState<PlaygroundFormState>(INITIAL_PLAYGROUND_FORM);
  const [question, setQuestion] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [inspectRunId, setInspectRunId] = useState<string | null>(null);
  const [panel, setPanel] = useState("settings");
  const trace = useLiveRunTrace(projectId, inspectRunId);
  const listEnd = useRef<HTMLLIElement>(null);

  // Default the KB to the session's KB, or the first available one.
  const session = sessions.data?.find((s) => s.id === sessionId);
  const knowledgeBaseId =
    form.knowledgeBaseId || session?.knowledge_base_id || knowledgeBases.data?.[0]?.id || "";

  // When the followed run finishes, refresh the conversation so the final answer and citations appear.
  const traceStatus = trace.state?.status;
  useEffect(() => {
    if (sessionId && traceStatus && isTerminalRunStatus(traceStatus)) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.messages(projectId, sessionId) });
    }
  }, [traceStatus, sessionId, projectId, queryClient]);

  useEffect(() => {
    listEnd.current?.scrollIntoView?.({ block: "end" });
  }, [messages.data?.length]);

  const newSession = () =>
    createSession.mutate(
      { knowledge_base_id: knowledgeBaseId || undefined },
      {
        onSuccess: (s) => {
          setSelectedSessionId(s.id);
          setInspectRunId(null);
        },
      },
    );

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    const text = question.trim();
    if (!text) return;
    if (!knowledgeBaseId) {
      setFormError("Select a knowledge base first.");
      return;
    }
    const result = toPlaygroundConfig(form);
    if (!result.ok) {
      setFormError(result.error);
      setPanel("settings");
      return;
    }
    setFormError(null);
    let targetSession = sessionId;
    if (!targetSession) {
      try {
        const created = await createSession.mutateAsync({ knowledge_base_id: knowledgeBaseId });
        targetSession = created.id;
        setSelectedSessionId(created.id);
      } catch (error) {
        setFormError(errorMessage(error));
        return;
      }
    }
    try {
      const response = await ask.mutateAsync({
        sessionId: targetSession,
        input: { question: text, knowledge_base_id: knowledgeBaseId, config: result.config },
      });
      setQuestion("");
      setInspectRunId(response.run.id);
    } catch (error) {
      setFormError(errorMessage(error));
    }
  };

  const onComposerKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submit();
    }
  };

  const pendingAnswer = messages.data?.some((m) => m.status === "pending") ?? false;

  return (
    <div className="flex h-full min-h-0 flex-col lg:flex-row">
      <aside
        aria-label="Sessions"
        className="shrink-0 border-b border-border bg-surface p-3 lg:w-56 lg:border-r lg:border-b-0"
      >
        <Button
          className="w-full"
          variant="secondary"
          size="sm"
          disabled={createSession.isPending}
          onClick={newSession}
        >
          <MessageSquarePlus /> New session
        </Button>
        {sessions.isLoading ? <LoadingState label="Loading sessions" /> : null}
        {sessions.error ? (
          <ErrorState error={sessions.error} onRetry={() => void sessions.refetch()} />
        ) : null}
        <ul className="mt-3 flex gap-1 overflow-x-auto lg:flex-col lg:overflow-visible">
          {sessions.data?.map((s) => (
            <li key={s.id} className="group flex items-center">
              <button
                type="button"
                onClick={() => {
                  setSelectedSessionId(s.id);
                  setInspectRunId(null);
                }}
                aria-current={s.id === sessionId ? "true" : undefined}
                className={cn(
                  "min-w-0 flex-1 truncate rounded-md px-2 py-1.5 text-left text-sm whitespace-nowrap",
                  s.id === sessionId
                    ? "bg-accent font-medium text-accent-foreground"
                    : "text-muted-foreground hover:bg-muted",
                )}
              >
                {s.title}
              </button>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Delete session ${s.title}`}
                className="opacity-60 hover:opacity-100"
                onClick={() => {
                  if (!window.confirm(`Delete session “${s.title}”?`)) return;
                  deleteSession.mutate(s.id);
                  if (s.id === sessionId) setSelectedSessionId(null);
                }}
              >
                <Trash2 />
              </Button>
            </li>
          ))}
        </ul>
      </aside>

      <section aria-label="Conversation" className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="flex items-center justify-between border-b border-border px-4 py-2">
          <h1 className="truncate text-sm font-semibold">{session?.title ?? "Playground"}</h1>
          <Button
            variant="ghost"
            size="sm"
            disabled={!sessionId || !messages.data?.length || clear.isPending}
            onClick={() => {
              if (window.confirm("Clear all messages in this session?")) clear.mutate();
            }}
          >
            <Eraser /> Clear
          </Button>
        </div>
        <LlmModeBanner projectId={projectId} />
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {knowledgeBases.data?.length === 0 ? (
            <EmptyState
              title="No knowledge base yet"
              description="Create a knowledge base and upload a document before asking questions."
            />
          ) : null}
          {messages.isLoading ? <LoadingState label="Loading messages" /> : null}
          {messages.error ? (
            <ErrorState error={messages.error} onRetry={() => void messages.refetch()} />
          ) : null}
          {(sessionId && messages.data?.length === 0) ||
          (!sessionId && !sessions.isLoading && (knowledgeBases.data?.length ?? 0) > 0) ? (
            <div className="flex flex-col items-center gap-3 py-10">
              <p className="text-center text-sm text-muted-foreground">
                Ask a question about your documents.
              </p>
              <ul aria-label="Suggested questions" className="flex flex-wrap justify-center gap-2">
                {PLAYGROUND_STARTER_QUESTIONS.map((q) => (
                  <li key={q}>
                    <button
                      type="button"
                      onClick={() => setQuestion(q)}
                      className="rounded-full border border-border px-3 py-1 text-xs hover:bg-muted"
                    >
                      {q}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <ol className="space-y-4" aria-live="polite">
            {messages.data?.map((m) => (
              <MessageItem
                key={m.id}
                message={m}
                inspecting={m.run_id !== null && m.run_id === inspectRunId}
                feedbackPending={feedback.isPending}
                onFeedback={(rating) => feedback.mutate({ messageId: m.id, rating })}
                onInspect={() => {
                  setInspectRunId(m.run_id);
                  setPanel("inspect");
                }}
              />
            ))}
            <li ref={listEnd} aria-hidden />
          </ol>
          {feedback.error ? (
            <p role="alert" className="text-sm text-danger">
              {errorMessage(feedback.error)}
            </p>
          ) : null}
        </div>
        <form
          onSubmit={(e) => void submit(e)}
          className="flex items-end gap-2 border-t border-border p-3"
        >
          <Textarea
            aria-label="Question"
            rows={2}
            className="min-h-12 flex-1 resize-none"
            placeholder="Ask a question (Enter to send, Shift+Enter for a new line)"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={onComposerKeyDown}
          />
          <Button type="submit" disabled={ask.isPending || pendingAnswer || question.trim() === ""}>
            <Send /> {ask.isPending ? "Sending…" : "Ask"}
          </Button>
        </form>
        {formError ? (
          <p role="alert" className="px-3 pb-3 text-sm text-danger">
            {formError}
          </p>
        ) : null}
      </section>

      <aside
        aria-label="Playground settings and inspection"
        className="min-h-0 shrink-0 overflow-y-auto border-t border-border bg-surface lg:w-96 lg:border-t-0 lg:border-l"
      >
        <Tabs value={panel} onValueChange={setPanel} className="flex flex-col">
          <TabsList className="sticky top-0 z-[1] bg-surface">
            <TabsTrigger value="settings">Settings</TabsTrigger>
            <TabsTrigger value="inspect">Inspect</TabsTrigger>
          </TabsList>
          <TabsContent value="settings" className="p-4">
            <PlaygroundConfigPanel
              form={{ ...form, knowledgeBaseId }}
              onChange={(patch) => setForm((f) => ({ ...f, knowledgeBaseId, ...patch }))}
              knowledgeBases={knowledgeBases.data ?? []}
              llmProviders={projectProviders.data?.llm ?? llmProviders.data ?? []}
              secrets={secrets.data ?? []}
            />
          </TabsContent>
          <TabsContent value="inspect" className="p-4">
            {inspectRunId ? (
              <RunInspector projectId={projectId} trace={trace} />
            ) : (
              <p className="text-sm text-muted-foreground">
                Select “Inspect” on an answer to see retrieved chunks, the prompt and the trace.
              </p>
            )}
          </TabsContent>
        </Tabs>
      </aside>
    </div>
  );
}
