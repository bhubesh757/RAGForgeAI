import { API_KEY_MAX_RATE_PER_MIN } from "@/config/constants";

/** Parse the rate-limit field: blank means "server default" (null). */
export function parseRateLimit(value: string): { ok: true; value: number | null } | { ok: false } {
  const trimmed = value.trim();
  if (trimmed === "") return { ok: true, value: null };
  if (!/^\d+$/.test(trimmed)) return { ok: false };
  const n = Number(trimmed);
  return n >= 1 && n <= API_KEY_MAX_RATE_PER_MIN ? { ok: true, value: n } : { ok: false };
}
