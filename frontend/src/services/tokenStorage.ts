/**
 * Persistence of the access token. Storage access can throw (private mode,
 * blocked site data), so every operation is guarded and degrades to in-memory.
 */

import { AUTH_TOKEN_STORAGE_KEY } from "@/config/constants";

let memoryToken: string | null = null;

export const tokenStorage = {
  /** Current token, or null when signed out. */
  get(): string | null {
    try {
      return window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) ?? memoryToken;
    } catch {
      return memoryToken;
    }
  },
  /** Persist a token (null clears it). */
  set(token: string | null): void {
    memoryToken = token;
    try {
      if (token === null) window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
      else window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
    } catch {
      // Storage unavailable: the in-memory copy keeps the session for this tab.
    }
  },
};
