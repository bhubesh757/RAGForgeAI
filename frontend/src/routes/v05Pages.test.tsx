import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { routes } from "@/app/routes";
import { tokenStorage } from "@/services/tokenStorage";
import { useAuthStore } from "@/stores/authStore";
import { knowledgeBase, makeDocument, makeMessage, project, user } from "@/test/fixtures";
import { apiError, json, mockApi, renderRoutes } from "@/test/utils";
import type { Deployment, OnboardingState } from "@/types/api";
import type { Share } from "@/types/share";
import type { KbSource } from "@/types/sources";

const NOW = "2026-12-01T12:00:00Z";

const base = {
  "GET /auth/me": () => json(user),
  "GET /projects/p1": () => json(project),
};

const deployment: Deployment = {
  id: "d1",
  name: "Support bot",
  slug: "support-bot",
  flow_id: "f1",
  flow_version_id: "v1",
  flow_version_number: 2,
  status: "active",
  invoke_url: "http://localhost:8000/api/v1/public/deployments/support-bot/invoke",
  created_at: NOW,
  updated_at: NOW,
  last_invoked_at: null,
  invocation_count: 0,
};

function makeShare(overrides: Partial<Share> = {}): Share {
  return {
    deployment_id: "d1",
    public_id: "pub_abcdefgh12345",
    enabled: true,
    title: "Support bot",
    welcome_message: "Hi!",
    starter_questions: [],
    accent_color: "#4f46e5",
    rate_limit_per_min: 30,
    daily_message_cap: 200,
    usage_today: { messages: 12, cap: 200 },
    rotated_at: null,
    updated_at: NOW,
    ...overrides,
  };
}

const deploymentMocks = {
  ...base,
  "GET /projects/p1/deployments": () => json({ items: [deployment] }),
  "GET /projects/p1/flows/f1": () => apiError(404, "not_found", "x"),
};

beforeEach(() => {
  tokenStorage.set("tok");
  useAuthStore.setState({ token: "tok", user: null });
});

describe("deployment share & embed", () => {
  it("enables public chat from defaults, then shows the link, snippet and usage", async () => {
    let share: Share | null = null;
    const { calls } = mockApi({
      ...deploymentMocks,
      "GET /projects/p1/deployments/d1/share": () =>
        share ? json(share) : apiError(404, "share_not_configured", "No share"),
      "PUT /projects/p1/deployments/d1/share": ({ body }) => {
        share = makeShare({ ...(body as Partial<Share>) });
        return json(share);
      },
    });
    renderRoutes(routes, "/projects/p1/deployments");
    await userEvent.click(await screen.findByText("Share & embed"));
    expect(await screen.findByText(/not locked to your domain/)).toBeInTheDocument();
    expect(screen.getByLabelText("Title")).toHaveValue("Support bot");

    await userEvent.click(screen.getByRole("button", { name: "Enable public chat" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({
        enabled: true,
        title: "Support bot",
        rate_limit_per_min: 30,
        daily_message_cap: 200,
      }),
    );
    expect(await screen.findByLabelText("Share link for Support bot")).toHaveTextContent(
      /\/c\/pub_abcdefgh12345$/,
    );
    expect(screen.getByLabelText("Widget snippet for Support bot")).toHaveTextContent(
      /widget\.js" data-chat="pub_abcdefgh12345" async/,
    );
    expect(screen.getByRole("meter", { name: "Messages today" })).toHaveAttribute(
      "aria-valuenow",
      "12",
    );
    expect(screen.getByRole("button", { name: "Disable public chat" })).toBeInTheDocument();
  });

  it("validates limits client-side and rotates the link through a confirm dialog", async () => {
    const { calls } = mockApi({
      ...deploymentMocks,
      "GET /projects/p1/deployments/d1/share": () => json(makeShare()),
      "POST /projects/p1/deployments/d1/share/rotate": () =>
        json(makeShare({ public_id: "pub_newnewnew99999" })),
    });
    renderRoutes(routes, "/projects/p1/deployments");
    await userEvent.click(await screen.findByText("Share & embed"));
    const rate = await screen.findByLabelText("Messages per minute");
    await userEvent.clear(rate);
    await userEvent.type(rate, "99");
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText(/whole number from 1 to 60/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PUT")).toBe(false);

    await userEvent.click(screen.getByRole("button", { name: /Rotate link/ }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Rotate link" }));
    expect(await screen.findByLabelText("Share link for Support bot")).toHaveTextContent(
      /pub_newnewnew99999/,
    );
  });

  it("lists conversations, opens a transcript and deletes one", async () => {
    const summary = {
      id: "c1",
      channel: "share",
      external_user: null,
      message_count: 2,
      preview: "What is Acme?",
      created_at: NOW,
      last_message_at: NOW,
    };
    let items = [summary];
    const { calls } = mockApi({
      ...deploymentMocks,
      "GET /projects/p1/deployments/d1/conversations": () => json({ items, total: items.length }),
      "GET /projects/p1/deployments/d1/conversations/c1": () =>
        json({
          conversation: summary,
          messages: [
            {
              id: "u",
              role: "user",
              content: "What is Acme?",
              citations: [],
              grounding: null,
              created_at: NOW,
            },
            {
              id: "a",
              role: "assistant",
              content: "A rocket company.",
              citations: [],
              grounding: { score: 0.5, label: "partial", method: "lexical" },
              feedback: -1,
              run_id: "r9",
              created_at: NOW,
            },
          ],
        }),
      "DELETE /projects/p1/deployments/d1/conversations/c1": () => {
        items = [];
        return json(null, 204);
      },
    });
    renderRoutes(routes, "/projects/p1/deployments");
    await userEvent.click(await screen.findByText("Conversations"));
    await userEvent.click(await screen.findByRole("button", { name: /^What is Acme\?/ }));
    expect(await screen.findByText("A rocket company.")).toBeInTheDocument();
    expect(screen.getByText("Partly grounded")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View run" })).toHaveAttribute(
      "href",
      "/projects/p1/runs/r9",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Delete conversation What is Acme?" }),
    );
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete conversation" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
    expect(await screen.findByText("No conversations yet")).toBeInTheDocument();
  });
});

describe("website sources", () => {
  const source: KbSource = {
    id: "src1",
    knowledge_base_id: "kb1",
    kind: "crawl",
    url: "https://docs.example.com/guide/",
    max_pages: 5,
    status: "idle",
    page_count: 4,
    last_synced_at: NOW,
    last_error: null,
    last_report: { added: 3, updated: 1, unchanged: 0, removed: 0, failed: 0 },
    created_at: NOW,
  };
  const kbMocks = {
    ...base,
    "GET /projects/p1/knowledge-bases/kb1": () => json(knowledgeBase),
    "GET /projects/p1/knowledge-bases/kb1/documents": () =>
      json({
        items: [makeDocument({ filename: "Guide", source_url: "https://docs.example.com/guide/" })],
      }),
  };

  it("shows the from-URL marker on imported documents", async () => {
    mockApi(kbMocks);
    renderRoutes(routes, "/projects/p1/knowledge-bases/kb1");
    expect(await screen.findByRole("link", { name: "from docs.example.com" })).toHaveAttribute(
      "href",
      "https://docs.example.com/guide/",
    );
  });

  it("adds a website, validates the URL, and reports sync results and errors", async () => {
    let sources: KbSource[] = [];
    const { calls } = mockApi({
      ...kbMocks,
      "GET /projects/p1/knowledge-bases/kb1/sources": () => json({ items: sources }),
      "POST /projects/p1/knowledge-bases/kb1/sources": () => {
        sources = [source];
        return json({ ...source, status: "syncing" }, 202);
      },
      "POST /projects/p1/knowledge-bases/kb1/sources/src1/sync": () =>
        apiError(409, "sync_in_progress", "A sync is already running for this organization."),
    });
    renderRoutes(routes, "/projects/p1/knowledge-bases/kb1");
    await userEvent.click(await screen.findByRole("tab", { name: "Website sources" }));
    expect(await screen.findByText("No website sources")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Add website/ }));
    const dialog = await screen.findByRole("dialog", { name: "Add website" });
    await userEvent.type(within(dialog).getByLabelText("URL"), "javascript:alert(1)");
    await userEvent.click(within(dialog).getByRole("button", { name: "Import" }));
    expect(within(dialog).getByText(/full http/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    await userEvent.clear(within(dialog).getByLabelText("URL"));
    await userEvent.type(within(dialog).getByLabelText("URL"), "https://docs.example.com/guide/");
    await userEvent.selectOptions(within(dialog).getByLabelText("What to import"), "crawl");
    await userEvent.clear(within(dialog).getByLabelText("Max pages"));
    await userEvent.type(within(dialog).getByLabelText("Max pages"), "5");
    await userEvent.click(within(dialog).getByRole("button", { name: "Import" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        kind: "crawl",
        url: "https://docs.example.com/guide/",
        max_pages: 5,
      }),
    );
    expect(
      await screen.findByText(/3 added, 1 updated, 0 unchanged, 0 removed/),
    ).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Sync https://docs.example.com/guide/ now" }),
    );
    expect(await screen.findByText(/A sync is already running/)).toBeInTheDocument();
  });
});

describe("onboarding", () => {
  const onboarding: OnboardingState = {
    documents_indexed: true,
    playground_asked: true,
    flow_run: false,
    evaluation_run: false,
    deployment_created: false,
    share_enabled: false,
  };

  it("creates the sample project in one click and shows the Getting started checklist", async () => {
    const { calls } = mockApi({
      ...base,
      "GET /projects": () => json({ items: [] }),
      "POST /projects/sample": () => json(project, 201),
      "GET /projects/p1/overview": () =>
        json({
          project,
          counts: { knowledge_bases: 1, documents: 6, flows: 1, runs: 1 },
          recent_runs: [],
          onboarding,
        }),
    });
    const { router } = renderRoutes(routes, "/");
    await userEvent.click(
      (await screen.findAllByRole("button", { name: /Explore a sample project/ }))[0],
    );
    await waitFor(() => expect(router.state.location.pathname).toBe("/projects/p1"));
    expect(calls.some((c) => c.method === "POST" && c.path === "/projects/sample")).toBe(true);
    expect(await screen.findByRole("heading", { name: "Getting started" })).toBeInTheDocument();
    expect(screen.getByText(/2 of 6 done/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Evaluate it\s*\(to do\)/ })).toHaveAttribute(
      "href",
      "/projects/p1/evaluation",
    );
    await userEvent.click(screen.getByRole("button", { name: "Dismiss getting started" }));
    expect(screen.queryByRole("heading", { name: "Getting started" })).not.toBeInTheDocument();
  });

  it("shows the sample project error (e.g. rate limited)", async () => {
    mockApi({
      ...base,
      "GET /projects": () => json({ items: [] }),
      "POST /projects/sample": () => apiError(429, "rate_limited", "Too many sample projects."),
    });
    renderRoutes(routes, "/");
    await userEvent.click(
      (await screen.findAllByRole("button", { name: /Explore a sample project/ }))[0],
    );
    expect(await screen.findByText(/Too many sample projects\./)).toBeInTheDocument();
  });
});

describe("playground trust signals", () => {
  const playgroundMocks = (llm: unknown[]) => ({
    ...base,
    "GET /projects/p1/knowledge-bases": () => json({ items: [knowledgeBase] }),
    "GET /projects/p1/secrets": () => json({ items: [] }),
    "GET /llm-providers": () => json({ items: [] }),
    "GET /projects/p1/providers": () => json({ llm, embedding: [] }),
    "GET /projects/p1/playground/sessions": () =>
      json({
        items: [
          {
            id: "s1",
            project_id: "p1",
            title: "S",
            knowledge_base_id: "kb1",
            created_at: NOW,
            updated_at: NOW,
          },
        ],
      }),
    "GET /projects/p1/playground/sessions/s1/messages": () =>
      json({
        items: [
          makeMessage({
            grounding: { score: 0.2, label: "not_grounded", method: "lexical" },
            citations: [
              {
                label: 1,
                chunk_id: "c1",
                document_id: "doc1",
                document_name: "Guide",
                chunk_index: 0,
                score: 0.9,
                excerpt: "text",
                source_url: "https://docs.example.com/guide/",
              },
            ],
          }),
        ],
      }),
  });

  it("labels the demo model and shows grounding and page links on answers", async () => {
    mockApi(
      playgroundMocks([
        {
          id: "local-extractive",
          display_name: "Local extractive",
          models: [],
          default_model: "x",
          configured: true,
          local_demo: true,
          credential_source: null,
        },
      ]),
    );
    renderRoutes(routes, "/projects/p1/playground");
    expect(await screen.findByText(/Local demo model/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add a Gemini key" })).toHaveAttribute(
      "href",
      "/account/api-keys",
    );
    expect(await screen.findByText("Not grounded")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "from docs.example.com" })).toBeInTheDocument();
  });

  it("names the live provider when a key is configured", async () => {
    mockApi(
      playgroundMocks([
        {
          id: "gemini",
          display_name: "Google Gemini",
          models: [],
          default_model: "gemini-3.5-flash",
          configured: true,
          local_demo: false,
          credential_source: "server",
          builtin: true,
        },
      ]),
    );
    renderRoutes(routes, "/projects/p1/playground");
    expect(
      await screen.findByText("Answers use Google Gemini via the built-in key."),
    ).toBeInTheDocument();
  });
});

describe("api key rate limit", () => {
  it("sets a per-key override", async () => {
    const key = {
      id: "k1",
      name: "CI",
      prefix: "rfk_abcdef",
      scopes: ["invoke"],
      created_at: NOW,
      last_used_at: null,
      revoked_at: null,
      rate_limit_per_minute: null,
    };
    const { calls } = mockApi({
      ...base,
      "GET /projects/p1/api-keys": () => json({ items: [key] }),
      "PATCH /projects/p1/api-keys/k1": () => json({ ...key, rate_limit_per_minute: 120 }),
    });
    renderRoutes(routes, "/projects/p1/api-keys");
    await userEvent.click(await screen.findByRole("button", { name: "Edit rate limit for CI" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Requests per minute"), "120");
    await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ rate_limit_per_minute: 120 }),
    );
  });
});

describe("audit log", () => {
  const settingsMocks = {
    ...base,
    "GET /embedding-providers": () => json({ items: [] }),
    "GET /llm-providers": () => json({ items: [] }),
  };

  it("lists audit events on the settings page", async () => {
    mockApi({
      ...settingsMocks,
      "GET /projects/p1/audit-events": () =>
        json({
          items: [
            {
              id: "e1",
              action: "share.rotated",
              target_type: "deployment",
              target_id: "d1",
              actor_email: "ada@example.com",
              ip: null,
              created_at: NOW,
              metadata: {},
            },
          ],
        }),
    });
    renderRoutes(routes, "/projects/p1/settings");
    expect(await screen.findByText("share.rotated")).toBeInTheDocument();
    expect(screen.getByText("ada@example.com")).toBeInTheDocument();
  });

  it("hides the section when the server has no audit route", async () => {
    mockApi({
      ...settingsMocks,
      "GET /projects/p1/audit-events": () => apiError(404, "not_found", "Not found"),
    });
    renderRoutes(routes, "/projects/p1/settings");
    expect(await screen.findByRole("heading", { name: "Settings" })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole("heading", { name: "Audit log" })).not.toBeInTheDocument(),
    );
  });
});
