import { CheckCircle2, Circle, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CHECKLIST, checklistDismissal, completedCount } from "@/features/onboarding/checklist";
import type { OnboardingState } from "@/types/api";

/** Dismissible Getting started checklist computed from real project data. */
export function GettingStarted({
  projectId,
  state,
}: {
  projectId: string;
  state: OnboardingState;
}) {
  const [dismissed, setDismissed] = useState(() => checklistDismissal.get(projectId));
  const done = completedCount(state);
  if (dismissed || done === CHECKLIST.length) return null;

  return (
    <Card className="mb-8 p-4" aria-labelledby="getting-started-title">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <h2 id="getting-started-title" className="text-base font-semibold">
            Getting started
          </h2>
          <p className="text-xs text-muted-foreground">
            {done} of {CHECKLIST.length} done: from documents to a chatbot on your website.
          </p>
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Dismiss getting started"
          onClick={() => {
            checklistDismissal.set(projectId);
            setDismissed(true);
          }}
        >
          <X />
        </Button>
      </div>
      <div
        role="progressbar"
        aria-label="Getting started progress"
        aria-valuemin={0}
        aria-valuemax={CHECKLIST.length}
        aria-valuenow={done}
        className="mb-3 h-1.5 overflow-hidden rounded-full bg-muted"
      >
        <div
          className="h-full bg-primary"
          style={{ width: `${(done / CHECKLIST.length) * 100}%` }}
        />
      </div>
      <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {CHECKLIST.map((item) => {
          const complete = state[item.key];
          return (
            <li key={item.key}>
              <Link
                to={item.to}
                className="flex h-full gap-2 rounded-md border border-border p-3 hover:bg-muted"
              >
                {complete ? (
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" aria-hidden />
                ) : (
                  <Circle className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
                )}
                <span>
                  <span className="block text-sm font-medium">
                    {item.label}
                    <span className="sr-only">{complete ? " (done)" : " (to do)"}</span>
                  </span>
                  <span className="block text-xs text-muted-foreground">{item.description}</span>
                </span>
              </Link>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}
