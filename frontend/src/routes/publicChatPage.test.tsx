import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { routes } from "@/app/routes";
import { PUBLIC_CHAT_STORAGE_PREFIX } from "@/config/constants";
import { tokenStorage } from "@/services/tokenStorage";
import { apiError, json, mockApi, renderRoutes } from "@/test/utils";
import type { ChatReply, PublicChatConfig } from "@/types/share";

const ID = "pub_abcdefgh12345";
const PATH = `/public/chat/${ID}`;

const config: PublicChatConfig = {
  title: "Acme Help",
  welcome_message: "Hi! Ask me about Acme.",
  starter_questions: ["What is Acme?"],
  accent_color: "#ff0000",
};

function reply(overrides: Partial<ChatReply> = {}): ChatReply {
  return {
    conversation_id: "conv-1",
    message_id: "m-1",
    status: "succeeded",
    answer: "Acme makes rockets [1].",
    citations: [
      {
        n: 1,
        title: "About Acme",
        source_url: "https://acme.example.com/about",
        snippet: "Acme builds rockets.",
      },
    ],
    grounding: { score: 0.82, label: "grounded", method: "lexical" },
    demo: true,
    error: null,
    ...overrides,
  };
}

async function ask(text: string) {
  // The composer is enabled once the branding has loaded.
  await waitFor(() => expect(screen.getByLabelText("Message")).toBeEnabled());
  await userEvent.type(screen.getByLabelText("Message"), text);
  await userEvent.click(screen.getByRole("button", { name: "Send" }));
}

beforeEach(() => {
  window.localStorage.clear();
});

describe("public chat page", () => {
  it("renders branding logged-out and answers with sources, grounding and the demo label", async () => {
    const { calls } = mockApi({
      [`GET ${PATH}`]: () => json(config),
      [`POST ${PATH}/messages`]: () => json(reply()),
    });
    renderRoutes(routes, `/c/${ID}`);
    expect(await screen.findByRole("heading", { name: "Acme Help" })).toBeInTheDocument();
    expect(screen.getByText("Hi! Ask me about Acme.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "What is Acme?" }));
    const answer = await screen.findByRole("article", { name: "Assistant answer" });
    expect(within(answer).getByText("Acme makes rockets [1].")).toBeInTheDocument();
    expect(within(answer).getByText("Grounded")).toBeInTheDocument();
    expect(within(answer).getByText("Demo model")).toBeInTheDocument();
    expect(within(answer).getByRole("link", { name: /acme\.example\.com\/about/ })).toHaveAttribute(
      "rel",
      expect.stringContaining("noopener"),
    );
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ message: "What is Acme?" });
    expect(window.localStorage.getItem(`${PUBLIC_CHAT_STORAGE_PREFIX}${ID}`)).toBe("conv-1");
  });

  it("sends the conversation id on follow-ups and never the user's token", async () => {
    tokenStorage.set("owner-token");
    let n = 0;
    const { fetchMock, calls } = mockApi({
      [`GET ${PATH}`]: () => json(config),
      [`POST ${PATH}/messages`]: () => json(reply({ message_id: `m-${++n}` })),
    });
    renderRoutes(routes, `/c/${ID}`);
    await ask("First");
    await screen.findByRole("article", { name: "Assistant answer" });
    await ask("And then?");
    await waitFor(() =>
      expect(screen.getAllByRole("article", { name: "Assistant answer" })).toHaveLength(2),
    );
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts[1].body).toEqual({ message: "And then?", conversation_id: "conv-1" });
    for (const [, init] of fetchMock.mock.calls) {
      expect(new Headers((init as RequestInit).headers).has("Authorization")).toBe(false);
    }
  });

  it("escapes HTML in answers and never links javascript: URLs", async () => {
    mockApi({
      [`GET ${PATH}`]: () => json(config),
      [`POST ${PATH}/messages`]: () =>
        json(
          reply({
            answer: '<img src=x onerror="alert(1)"><b>bold</b>',
            citations: [
              {
                n: 1,
                title: "<script>x</script>",
                source_url: "javascript:alert(1)",
                snippet: "s",
              },
            ],
          }),
        ),
    });
    const { container } = renderRoutes(routes, `/c/${ID}`);
    await ask("hi");
    const answer = await screen.findByRole("article", { name: "Assistant answer" });
    expect(
      within(answer).getByText('<img src=x onerror="alert(1)"><b>bold</b>'),
    ).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(within(answer).queryByRole("link")).not.toBeInTheDocument();
  });

  it("shows the daily cap message and gives the text back", async () => {
    mockApi({
      [`GET ${PATH}`]: () => json(config),
      [`POST ${PATH}/messages`]: () =>
        apiError(429, "daily_cap_reached", "Daily cap", { retry_after_seconds: 3600 }),
    });
    renderRoutes(routes, `/c/${ID}`);
    await ask("Hello?");
    expect(await screen.findByRole("alert")).toHaveTextContent(/daily message limit/);
    expect(screen.getByLabelText("Message")).toHaveValue("Hello?");
    expect(screen.queryByRole("article", { name: "Your message" })).not.toBeInTheDocument();
  });

  it("shows a not-available page for an unknown or disabled link", async () => {
    mockApi({ [`GET ${PATH}`]: () => apiError(404, "not_found", "Not found") });
    renderRoutes(routes, `/c/${ID}`);
    expect(
      await screen.findByRole("heading", { name: "This chat isn't available" }),
    ).toBeInTheDocument();
  });

  it("restores a stored conversation and starts a new chat on request", async () => {
    window.localStorage.setItem(`${PUBLIC_CHAT_STORAGE_PREFIX}${ID}`, "conv-9");
    const { calls } = mockApi({
      [`GET ${PATH}`]: () => json(config),
      [`GET ${PATH}/conversations/conv-9`]: () =>
        json({
          conversation_id: "conv-9",
          messages: [
            {
              id: "u1",
              role: "user",
              content: "Earlier question",
              citations: [],
              grounding: null,
              created_at: "2026-12-01T00:00:00Z",
            },
            {
              id: "a1",
              role: "assistant",
              content: "Earlier answer",
              citations: [],
              grounding: null,
              created_at: "2026-12-01T00:00:01Z",
            },
          ],
        }),
      [`POST ${PATH}/messages`]: () => json(reply({ conversation_id: "conv-10" })),
    });
    renderRoutes(routes, `/c/${ID}`);
    expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /New chat/ }));
    expect(screen.queryByText("Earlier answer")).not.toBeInTheDocument();
    await ask("Fresh");
    await screen.findByText("Acme makes rockets [1].");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ message: "Fresh" });
  });

  it("records feedback on an answer", async () => {
    const { calls } = mockApi({
      [`GET ${PATH}`]: () => json(config),
      [`POST ${PATH}/messages`]: () => json(reply()),
      [`POST ${PATH}/messages/m-1/feedback`]: () => json(null, 204),
    });
    renderRoutes(routes, `/c/${ID}`);
    await ask("q");
    await userEvent.click(await screen.findByRole("button", { name: "Helpful" }));
    expect(screen.getByRole("button", { name: "Helpful" })).toHaveAttribute("aria-pressed", "true");
    await waitFor(() =>
      expect(calls.find((c) => c.path.endsWith("/feedback"))?.body).toEqual({ rating: 1 }),
    );
  });
});
