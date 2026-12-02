import type { ProjectLlmProvider } from "@/types/api";

export type LlmMode =
  | { kind: "live"; provider: string; source: "personal_key" | "project_secret" | "server" }
  | { kind: "demo" };

/**
 * Which LLM the project will use, mirroring the server's order: personal key, project secret,
 * built-in server key, otherwise the local demo model.
 */
export function activeLlmMode(providers: ProjectLlmProvider[] | undefined): LlmMode {
  const real = (providers ?? []).filter((p) => !p.local_demo);
  for (const source of ["personal_key", "project_secret"] as const) {
    const match = real.find((p) => p.credential_source === source);
    if (match) return { kind: "live", provider: match.display_name, source };
  }
  const builtin = real.find((p) => p.builtin || p.credential_source === "server");
  if (builtin) return { kind: "live", provider: builtin.display_name, source: "server" };
  return { kind: "demo" };
}
