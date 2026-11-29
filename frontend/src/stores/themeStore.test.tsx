import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { routes } from "@/app/routes";
import { THEME_STORAGE_KEY } from "@/config/constants";
import { readThemePreference, resolveTheme, useThemeStore } from "@/stores/themeStore";
import { renderRoutes } from "@/test/utils";

beforeEach(() => {
  useThemeStore.setState({ preference: "system", resolved: "light" });
  delete document.documentElement.dataset.theme;
});

describe("theme toggle", () => {
  it("is available on the auth page, persists the choice and sets data-theme on <html>", async () => {
    renderRoutes(routes, "/login");
    const group = await screen.findByRole("group", { name: "Color theme" });
    expect(group).toBeInTheDocument();
    const dark = screen.getByRole("button", { name: "Dark theme" });
    expect(screen.getByRole("button", { name: "System theme" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    await userEvent.click(dark);
    expect(dark).toHaveAttribute("aria-pressed", "true");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    expect(readThemePreference()).toBe("dark");

    await userEvent.click(screen.getByRole("button", { name: "Light theme" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
  });

  it("is keyboard operable", async () => {
    renderRoutes(routes, "/login");
    const light = await screen.findByRole("button", { name: "Light theme" });
    light.focus();
    await userEvent.keyboard("{Tab}{Enter}");
    expect(screen.getByRole("button", { name: "Dark theme" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("resolves System from the OS preference", () => {
    vi.stubGlobal(
      "matchMedia",
      (query: string) => ({ matches: query.includes("dark"), media: query }) as MediaQueryList,
    );
    expect(resolveTheme("system")).toBe("dark");
    useThemeStore.getState().setPreference("system");
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("falls back to System when storage is unavailable or holds junk", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "neon");
    expect(readThemePreference()).toBe("system");
    const spy = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(readThemePreference()).toBe("system");
    const setSpy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => useThemeStore.getState().setPreference("dark")).not.toThrow();
    expect(document.documentElement.dataset.theme).toBe("dark");
    spy.mockRestore();
    setSpy.mockRestore();
  });
});
