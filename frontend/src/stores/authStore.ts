/** Session state: the access token and the signed-in user. */

import { create } from "zustand";

import { tokenStorage } from "@/services/tokenStorage";
import type { User } from "@/types/api";

interface AuthState {
  token: string | null;
  user: User | null;
  /** Store a new session after login/registration. */
  signIn: (token: string, user: User) => void;
  /** Record the user fetched for an existing token. */
  setUser: (user: User) => void;
  /** Clear the session (logout or expired token). */
  signOut: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token: tokenStorage.get(),
  user: null,
  signIn: (token, user) => {
    tokenStorage.set(token);
    set({ token, user });
  },
  setUser: (user) => set({ user }),
  signOut: () => {
    tokenStorage.set(null);
    set({ token: null, user: null });
  },
}));
