/** Helpers for LLM `credential` references (personal key ID or project secret name). */

import type { ProjectLlmProvider } from "@/types/api";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Whether a `credential` value refers to a personal key (UUID) rather than a secret name. */
export function isPersonalKeyRef(value: string): boolean {
  return UUID_PATTERN.test(value);
}

/** Built-in option label, e.g. "Built-in (RAGForge Gemini)". */
export function builtinLabel(provider: ProjectLlmProvider): string {
  return provider.id === "gemini"
    ? "Built-in (RAGForge Gemini)"
    : `Built-in (RAGForge ${provider.display_name})`;
}
