import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { routes } from "@/app/routes";
import { tokenStorage } from "@/services/tokenStorage";
import { useAuthStore } from "@/stores/authStore";
import { makeRunDetail, project, user } from "@/test/fixtures";
import { apiError, json, mockApi, renderRoutes } from "@/test/utils";

function signIn() {
  tokenStorage.set("tok");
  useAuthStore.setState({ token: "tok", user: null });
}

describe("authentication", () => {
  it("redirects anonymous users to login, signs in and lands on the dashboard", async () => {
    const { calls } = mockApi({
      "POST /auth/login": () => json({ access_token: "tok-1", token_type: "bearer", user }),
      "GET /auth/me": () => json(user),
      "GET /projects": () => json({ items: [project] }),
    });
    const { router } = renderRoutes(routes, "/");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Handbook QA")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/");
    expect(calls.find((c) => c.path === "/auth/login")?.body).toEqual({
      email: "ada@example.com",
      password: "correct-horse",
    });
    expect(tokenStorage.get()).toBe("tok-1");
  });

  it("shows the server's error message on bad credentials", async () => {
    mockApi({
      "POST /auth/login": () => apiError(401, "unauthenticated", "Invalid email or password."),
    });
    renderRoutes(routes, "/login");
    await userEvent.type(await screen.findByLabelText("Email"), "a@b.co");
    await userEvent.type(screen.getByLabelText("Password"), "wrongpass");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
  });
});

describe("dashboard", () => {
  it("guides first-time users with an empty state and creates a project", async () => {
    signIn();
    const { calls } = mockApi({
      "GET /auth/me": () => json(user),
      "GET /projects": () => json({ items: [] }),
      "POST /projects": () => json(project, 201),
      "GET /projects/p1": () => json(project),
      "GET /projects/p1/overview": () =>
        json({
          project,
          counts: { knowledge_bases: 0, documents: 0, flows: 0, runs: 0 },
          recent_runs: [],
        }),
    });
    const { router } = renderRoutes(routes, "/");
    expect(await screen.findByText("Create your first project")).toBeInTheDocument();

    await userEvent.click(screen.getAllByRole("button", { name: /New project/ })[0]);
    const dialog = await screen.findByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Name"), "Handbook QA");
    await userEvent.click(within(dialog).getByRole("button", { name: "Create project" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/projects/p1"));
    expect(calls.find((c) => c.method === "POST" && c.path === "/projects")?.body).toEqual({
      name: "Handbook QA",
      description: "",
    });
    expect(await screen.findByText("No runs yet")).toBeInTheDocument();
  });

  it("shows an error state with retry when projects fail to load", async () => {
    signIn();
    mockApi({
      "GET /auth/me": () => json(user),
      "GET /projects": () => apiError(500, "internal_error", "Database unavailable."),
    });
    renderRoutes(routes, "/");
    expect(
      await screen.findByText(/Database unavailable\./, {}, { timeout: 4000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

describe("run detail", () => {
  it("renders a finished run's metrics, outputs and node trace without fabricating unknown metrics", async () => {
    signIn();
    mockApi({
      "GET /auth/me": () => json(user),
      "GET /projects/p1": () => json(project),
      "GET /projects/p1/runs/r1": () => json(makeRunDetail()),
    });
    renderRoutes(routes, "/projects/p1/runs/r1");
    expect(await screen.findByText("Run details")).toBeInTheDocument();
    expect(await screen.findByText("42 ms")).toBeInTheDocument();
    expect(screen.getByText("Cost").nextElementSibling).toHaveTextContent("—");
    expect(screen.getByLabelText("Run outputs")).toHaveTextContent("HELLO");
    await userEvent.click(
      within(screen.getByRole("list", { name: "Node trace" })).getByText("input_1"),
    );
    expect(screen.getByText("read input")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Cancel run/ })).not.toBeInTheDocument();
  });
});
