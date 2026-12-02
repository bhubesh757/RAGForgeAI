/**
 * Remembers the visitor's conversation id per public chat so a reload continues the same
 * conversation. Storage can be unavailable (private mode, blocked site data), so every access
 * is guarded and the chat simply starts fresh when it fails.
 */

import { PUBLIC_CHAT_STORAGE_PREFIX } from "@/config/constants";

const key = (publicId: string) => `${PUBLIC_CHAT_STORAGE_PREFIX}${publicId}`;

export const conversationStore = {
  get(publicId: string): string | null {
    try {
      return window.localStorage.getItem(key(publicId));
    } catch {
      return null;
    }
  },
  set(publicId: string, conversationId: string): void {
    try {
      window.localStorage.setItem(key(publicId), conversationId);
    } catch {
      // Not persisted: the conversation still works until the page is closed.
    }
  },
  clear(publicId: string): void {
    try {
      window.localStorage.removeItem(key(publicId));
    } catch {
      // Nothing stored.
    }
  },
};
