/**
 * Theme preference (light / dark / system), persisted in localStorage and applied as
 * `data-theme` on <html>. The inline script in `index.html` applies the same logic before
 * first paint; keep the storage key and attribute in sync with it.
 */

import { create } from "zustand";

import { THEME_STORAGE_KEY, THEME_TRANSITION_MS } from "@/config/constants";

export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

const DARK_QUERY = "(prefers-color-scheme: dark)";
const PREFERENCES: readonly ThemePreference[] = ["light", "dark", "system"];

/** Read the stored preference; storage may be unavailable (private mode, blocked). */
export function readThemePreference(): ThemePreference {
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return PREFERENCES.includes(stored as ThemePreference) ? (stored as ThemePreference) : "system";
  } catch {
    return "system";
  }
}

function writeThemePreference(preference: ThemePreference): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    // Persisting is a convenience only.
  }
}

function systemPrefersDark(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia(DARK_QUERY).matches;
}

/** Concrete theme for a preference. */
export function resolveTheme(preference: ThemePreference): ResolvedTheme {
  if (preference === "system") return systemPrefersDark() ? "dark" : "light";
  return preference;
}

function applyTheme(theme: ResolvedTheme, animate: boolean): void {
  const root = document.documentElement;
  if (animate) {
    root.classList.add("theme-transition");
    window.setTimeout(() => root.classList.remove("theme-transition"), THEME_TRANSITION_MS);
  }
  root.dataset.theme = theme;
  root.style.colorScheme = theme;
}

interface ThemeState {
  preference: ThemePreference;
  resolved: ResolvedTheme;
  setPreference: (preference: ThemePreference) => void;
  /** Re-resolve after the OS color scheme changed (only matters for "system"). */
  syncSystem: () => void;
}

const initialPreference = readThemePreference();

export const useThemeStore = create<ThemeState>((set, get) => ({
  preference: initialPreference,
  resolved: resolveTheme(initialPreference),
  setPreference: (preference) => {
    writeThemePreference(preference);
    const resolved = resolveTheme(preference);
    applyTheme(resolved, true);
    set({ preference, resolved });
  },
  syncSystem: () => {
    if (get().preference !== "system") return;
    const resolved = resolveTheme("system");
    applyTheme(resolved, true);
    set({ resolved });
  },
}));

/** Apply the current preference and follow OS changes. Call once at startup. */
export function initTheme(): () => void {
  applyTheme(useThemeStore.getState().resolved, false);
  if (typeof window.matchMedia !== "function") return () => undefined;
  const media = window.matchMedia(DARK_QUERY);
  const onChange = () => useThemeStore.getState().syncSystem();
  media.addEventListener?.("change", onChange);
  return () => media.removeEventListener?.("change", onChange);
}
