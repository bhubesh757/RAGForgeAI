import { CheckCircle2, Wrench, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { AgentStep } from "@/features/runs/agentSteps";
import { formatDuration } from "@/lib/format";

/** Vertical timeline of an agent's tool calls and final answer. */
export function AgentStepsTimeline({ steps, label }: { steps: AgentStep[]; label: string }) {
  if (steps.length === 0) {
    return <p className="text-xs text-muted-foreground">The agent recorded no steps.</p>;
  }
  return (
    <ol aria-label={label} className="relative space-y-3 border-l border-border pl-5">
      {steps.map((s, i) => {
        const error = s.type === "tool_call" && s.is_error;
        const Icon = s.type === "answer" ? CheckCircle2 : error ? XCircle : Wrench;
        return (
          <li key={`${s.step}-${i}`} className="relative">
            <span
              className="absolute top-0.5 -left-[1.6rem] grid size-5 place-items-center rounded-full border border-border bg-surface"
              aria-hidden
            >
              <Icon
                className={
                  error
                    ? "size-3 text-danger"
                    : s.type === "answer"
                      ? "size-3 text-success"
                      : "size-3 text-muted-foreground"
                }
              />
            </span>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-muted-foreground">Step {s.step}</span>
              {s.type === "tool_call" ? (
                <span className="font-mono font-medium">{s.tool}</span>
              ) : (
                <span className="font-medium">Final answer</span>
              )}
              {error ? <Badge tone="danger">error</Badge> : null}
              <span className="ml-auto text-muted-foreground tabular-nums">
                {formatDuration(s.duration_ms)}
              </span>
            </div>
            {s.type === "tool_call" ? (
              <dl className="mt-1 grid gap-1 text-xs">
                <div>
                  <dt className="sr-only">Arguments</dt>
                  <dd className="rounded bg-muted px-2 py-1 font-mono break-words whitespace-pre-wrap">
                    {s.arguments_preview || "{}"}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Result</dt>
                  <dd
                    className={
                      error
                        ? "font-mono break-words whitespace-pre-wrap text-danger"
                        : "font-mono break-words whitespace-pre-wrap"
                    }
                  >
                    {s.result_preview || "—"}
                  </dd>
                </div>
              </dl>
            ) : (
              <p className="mt-1 text-xs break-words whitespace-pre-wrap">{s.text_preview}</p>
            )}
          </li>
        );
      })}
    </ol>
  );
}
