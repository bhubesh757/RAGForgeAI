/** Normalize list endpoints: the API wraps lists as `{items}`; tolerate a bare array too. */

import { request } from "@/services/http";
import type { ListResponse } from "@/types/api";

export async function requestList<T>(path: string): Promise<T[]> {
  const body = await request<ListResponse<T> | T[]>(path);
  return Array.isArray(body) ? body : (body.items ?? []);
}
