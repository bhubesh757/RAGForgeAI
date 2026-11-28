/** Auth endpoints (`/auth/*`). */

import { request } from "@/services/http";
import type { AuthResponse, LoginRequest, RegisterRequest, User } from "@/types/api";

export const authApi = {
  /** Exchange credentials for an access token. */
  login: (body: LoginRequest) => request<AuthResponse>("/auth/login", { method: "POST", body }),
  /** Create an account (and personal organization) and sign in. */
  register: (body: RegisterRequest) =>
    request<AuthResponse>("/auth/register", { method: "POST", body }),
  /** Current user for the stored token. */
  me: () => request<User>("/auth/me"),
};
