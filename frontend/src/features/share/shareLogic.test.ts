import { describe, expect, it } from "vitest";

import { describeChatFailure } from "@/features/publicChat/chatErrors";
import { parseRateLimit } from "@/features/apiKeys/rateLimit";
import { CHECKLIST, completedCount } from "@/features/onboarding/checklist";
import { shareFormFrom, toShareInput } from "@/features/share/shareForm";
import { appBaseUrl, shareUrl, widgetSnippet } from "@/features/share/shareLinks";
import { validateSourceForm } from "@/features/sources/sourceForm";
import { activeLlmMode } from "@/features/trust/llmMode";
import { safeHttpUrl } from "@/features/trust/safeUrl";
import { ApiError } from "@/services/http";
import type { ProjectLlmProvider } from "@/types/api";

describe("share links", () => {
  it("builds the hosted page and widget snippet under the GitHub Pages base path", () => {
    const base = appBaseUrl("https://bhubesh757.github.io", "/RAGForgeAI/");
    expect(base).toBe("https://bhubesh757.github.io/RAGForgeAI/");
    expect(shareUrl("abc123XYZ_-", base)).toBe(
      "https://bhubesh757.github.io/RAGForgeAI/c/abc123XYZ_-",
    );
    expect(widgetSnippet("abc123XYZ_-", base)).toBe(
      '<script src="https://bhubesh757.github.io/RAGForgeAI/widget.js" data-chat="abc123XYZ_-" async></script>',
    );
  });

  it("adds the trailing slash to a base path without one and works at the root", () => {
    expect(appBaseUrl("http://localhost:5173", "/")).toBe("http://localhost:5173/");
    expect(appBaseUrl("https://x.dev", "/app")).toBe("https://x.dev/app/");
  });
});

describe("share form", () => {
  const valid = shareFormFrom(null, "Support bot");

  it("defaults to the deployment name, 30/min and 200/day", () => {
    const result = toShareInput(valid);
    expect(result).toEqual({
      ok: true,
      input: expect.objectContaining({
        title: "Support bot",
        rate_limit_per_min: 30,
        daily_message_cap: 200,
        starter_questions: [],
      }),
    });
  });

  it("splits starters by line and drops blanks", () => {
    const result = toShareInput({ ...valid, starters: " What is it? \n\nHow much?\n" });
    expect(result.ok && result.input.starter_questions).toEqual(["What is it?", "How much?"]);
  });

  it.each([
    [{ title: "  " }, "title"],
    [{ starters: "a\nb\nc\nd\ne" }, "starters"],
    [{ accent: "red" }, "accent"],
    [{ accent: "#12345" }, "accent"],
    [{ ratePerMin: "0" }, "ratePerMin"],
    [{ ratePerMin: "61" }, "ratePerMin"],
    [{ ratePerMin: "2.5" }, "ratePerMin"],
    [{ dailyCap: "2001" }, "dailyCap"],
  ])("rejects %o", (patch, field) => {
    const result = toShareInput({ ...valid, ...patch });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.field).toBe(field);
  });
});

describe("safe URLs", () => {
  it("only allows absolute http(s) URLs", () => {
    expect(safeHttpUrl("https://docs.example.com/a")).toBe("https://docs.example.com/a");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpUrl("data:text/html,hi")).toBeNull();
    expect(safeHttpUrl("/relative")).toBeNull();
    expect(safeHttpUrl(null)).toBeNull();
  });

  it("validates the add-website form", () => {
    expect(validateSourceForm("https://docs.example.com", "10")).toBeNull();
    expect(validateSourceForm("ftp://x", "10")).toMatch(/http/);
    expect(validateSourceForm("https://x.dev", "21")).toMatch(/between 1 and 20/);
  });
});

describe("public chat failures", () => {
  const err = (status: number, code: string, details?: Record<string, unknown>) =>
    new ApiError({ status, code, message: "internal detail", details });

  it("maps limits and unavailability to visitor-friendly text without internal details", () => {
    expect(describeChatFailure(err(429, "daily_cap_reached"))).toEqual({
      kind: "retry",
      message: expect.stringMatching(/daily message limit/),
    });
    expect(describeChatFailure(err(429, "rate_limited", { retry_after_seconds: 4.2 }))).toEqual({
      kind: "retry",
      message: expect.stringMatching(/in 5 seconds/),
    });
    expect(describeChatFailure(err(404, "not_found"))).toEqual({ kind: "unavailable" });
    expect(describeChatFailure(err(409, "conversation_full")).kind).toBe("conversation_reset");
    const generic = describeChatFailure(err(500, "internal_error"));
    expect(generic.kind === "retry" && generic.message).not.toMatch(/internal detail/);
    expect(describeChatFailure(new DOMException("aborted", "AbortError"))).toEqual({
      kind: "retry",
      message: expect.stringMatching(/too long/),
    });
  });
});

describe("active LLM mode", () => {
  const provider = (overrides: Partial<ProjectLlmProvider>): ProjectLlmProvider => ({
    id: "gemini",
    display_name: "Google Gemini",
    models: [],
    default_model: "gemini-3.5-flash",
    configured: false,
    local_demo: false,
    credential_source: null,
    ...overrides,
  });

  it("is demo when only the local model is available", () => {
    expect(
      activeLlmMode([provider({}), provider({ id: "local", local_demo: true, configured: true })]),
    ).toEqual({ kind: "demo" });
    expect(activeLlmMode(undefined)).toEqual({ kind: "demo" });
  });

  it("prefers a personal key, then a project secret, then the built-in key", () => {
    expect(activeLlmMode([provider({ builtin: true, credential_source: "server" })])).toMatchObject(
      {
        kind: "live",
        source: "server",
      },
    );
    expect(
      activeLlmMode([
        provider({ builtin: true, credential_source: "server" }),
        provider({ id: "openai", display_name: "OpenAI", credential_source: "personal_key" }),
      ]),
    ).toMatchObject({ kind: "live", provider: "OpenAI", source: "personal_key" });
  });
});

describe("misc helpers", () => {
  it("parses API key rate limits (blank = default)", () => {
    expect(parseRateLimit("")).toEqual({ ok: true, value: null });
    expect(parseRateLimit("120")).toEqual({ ok: true, value: 120 });
    expect(parseRateLimit("0")).toEqual({ ok: false });
    expect(parseRateLimit("601")).toEqual({ ok: false });
  });

  it("counts completed checklist items", () => {
    expect(CHECKLIST).toHaveLength(6);
    expect(
      completedCount({
        documents_indexed: true,
        playground_asked: true,
        flow_run: false,
        evaluation_run: false,
        deployment_created: true,
        share_enabled: false,
      }),
    ).toBe(3);
  });
});
