import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { routes } from "@/app/routes";
import { tokenStorage } from "@/services/tokenStorage";
import { useAuthStore } from "@/stores/authStore";
import { project, user } from "@/test/fixtures";
import { apiError, json, mockApi, renderRoutes } from "@/test/utils";
import type { LlmKey } from "@/types/api";

const NOW = "2026-11-29T12:00:00Z";
const key: LlmKey = {
  id: "0b6f2d2e-1c1a-4c55-9a43-7d1f1f6f0a01",
  provider: "anthropic",
  label: "Personal",
  preview: "••••wxyz",
  is_default: false,
  created_at: NOW,
  updated_at: NOW,
  last_used_at: null,
};

beforeEach(() => {
  tokenStorage.set("tok");
  useAuthStore.setState({ token: "tok", user });
});

describe("My API keys", () => {
  it("is reachable from the account menu", async () => {
    mockApi({
      "GET /auth/me": () => json(user),
      "GET /projects": () => json({ items: [project] }),
      "GET /me/llm-keys": () => json({ items: [] }),
    });
    const { router } = renderRoutes(routes, "/");
    await userEvent.click(await screen.findByRole("button", { name: "Account menu" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "My API keys" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/account/api-keys"));
    expect(await screen.findByText("No personal keys yet")).toBeInTheDocument();
  });

  it("shows loading and error states", async () => {
    mockApi({
      "GET /auth/me": () => json(user),
      "GET /me/llm-keys": () => apiError(403, "forbidden", "Keys unavailable."),
    });
    renderRoutes(routes, "/account/api-keys");
    expect(await screen.findByText(/Keys unavailable\./)).toBeInTheDocument();
  });

  it("adds a key as default without ever displaying the value", async () => {
    let items: LlmKey[] = [];
    const { calls } = mockApi({
      "GET /auth/me": () => json(user),
      "GET /me/llm-keys": () => json({ items }),
      "POST /me/llm-keys": () => {
        items = [{ ...key, is_default: true }];
        return json(items[0], 201);
      },
    });
    renderRoutes(routes, "/account/api-keys");
    await userEvent.click((await screen.findAllByRole("button", { name: /Add key/ }))[0]);
    const dialog = await screen.findByRole("dialog");
    await userEvent.selectOptions(within(dialog).getByLabelText("Provider"), "anthropic");
    await userEvent.type(within(dialog).getByLabelText("Label"), "Personal");
    const input = within(dialog).getByLabelText("API key");
    expect(input).toHaveAttribute("type", "password");
    await userEvent.type(input, "sk-ant-supersecret-wxyz");
    await userEvent.click(within(dialog).getByLabelText(/Use as my default Anthropic key/));
    await userEvent.click(within(dialog).getByRole("button", { name: "Add key" }));

    expect(await screen.findByText("••••wxyz")).toBeInTheDocument();
    expect(screen.getByText("default")).toBeInTheDocument();
    expect(screen.queryByText(/supersecret/)).not.toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      provider: "anthropic",
      label: "Personal",
      api_key: "sk-ant-supersecret-wxyz",
      is_default: true,
    });
  });

  it("edits only changed fields and deletes after confirmation", async () => {
    const { calls } = mockApi({
      "GET /auth/me": () => json(user),
      "GET /me/llm-keys": () => json({ items: [key] }),
      [`PATCH /me/llm-keys/${key.id}`]: () => json({ ...key, is_default: true }),
      [`DELETE /me/llm-keys/${key.id}`]: () => json(null, 204),
    });
    renderRoutes(routes, "/account/api-keys");
    await userEvent.click(await screen.findByRole("button", { name: "Edit key Personal" }));
    let dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Provider")).toBeDisabled();
    await userEvent.click(within(dialog).getByLabelText(/Use as my default/));
    await userEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ is_default: true }),
    );

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await userEvent.click(screen.getByRole("button", { name: "Delete key Personal" }));
    dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete key" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });
});
