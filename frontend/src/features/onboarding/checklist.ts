/** Getting started checklist items, derived from the overview's `onboarding` flags (Contract O). */

import { ONBOARDING_DISMISSED_PREFIX } from "@/config/constants";
import type { OnboardingState } from "@/types/api";

export interface ChecklistItem {
  key: keyof OnboardingState;
  label: string;
  description: string;
  /** Path relative to the project. */
  to: string;
}

export const CHECKLIST: readonly ChecklistItem[] = [
  {
    key: "documents_indexed",
    label: "Add knowledge",
    description: "Upload a document or import a website into a knowledge base.",
    to: "knowledge-bases",
  },
  {
    key: "playground_asked",
    label: "Ask a question",
    description: "Get a cited answer in the playground.",
    to: "playground",
  },
  {
    key: "flow_run",
    label: "Run a flow",
    description: "Build or open a flow and run it to see a node-by-node trace.",
    to: "flows",
  },
  {
    key: "evaluation_run",
    label: "Evaluate it",
    description: "Score answers and retrieval against a dataset of test questions.",
    to: "evaluation",
  },
  {
    key: "deployment_created",
    label: "Deploy",
    description: "Publish a flow version as an API endpoint.",
    to: "deployments",
  },
  {
    key: "share_enabled",
    label: "Share it",
    description: "Turn on public chat and add the widget to your website.",
    to: "deployments",
  },
];

export function completedCount(state: OnboardingState): number {
  return CHECKLIST.filter((item) => state[item.key]).length;
}

const dismissedKey = (projectId: string) => `${ONBOARDING_DISMISSED_PREFIX}${projectId}`;

/** Browser storage can be unavailable; the checklist then simply shows again. */
export const checklistDismissal = {
  get(projectId: string): boolean {
    try {
      return window.localStorage.getItem(dismissedKey(projectId)) === "1";
    } catch {
      return false;
    }
  },
  set(projectId: string): void {
    try {
      window.localStorage.setItem(dismissedKey(projectId), "1");
    } catch {
      // Dismissed for this page view only.
    }
  },
};
