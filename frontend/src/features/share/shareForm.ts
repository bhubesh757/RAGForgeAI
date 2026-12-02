/** Share settings form state, defaults and validation (bounds from Contract P). */

import {
  HEX_COLOR_PATTERN,
  SHARE_DEFAULT_ACCENT,
  SHARE_DEFAULT_DAILY_CAP,
  SHARE_DEFAULT_RATE_PER_MIN,
  SHARE_MAX_DAILY_CAP,
  SHARE_MAX_RATE_PER_MIN,
  SHARE_MAX_STARTERS,
  SHARE_MIN_DAILY_CAP,
  SHARE_MIN_RATE_PER_MIN,
  SHARE_STARTER_MAX,
  SHARE_TITLE_MAX,
  SHARE_WELCOME_MAX,
} from "@/config/constants";
import type { Share, ShareUpdateInput } from "@/types/share";

export interface ShareFormState {
  title: string;
  welcome: string;
  /** One starter question per line. */
  starters: string;
  accent: string;
  ratePerMin: string;
  dailyCap: string;
}

export function shareFormFrom(share: Share | null, fallbackTitle: string): ShareFormState {
  return {
    title: share?.title ?? fallbackTitle.slice(0, SHARE_TITLE_MAX),
    welcome: share?.welcome_message ?? "Hi! Ask me anything about our documentation.",
    starters: (share?.starter_questions ?? []).join("\n"),
    accent: share?.accent_color ?? SHARE_DEFAULT_ACCENT,
    ratePerMin: String(share?.rate_limit_per_min ?? SHARE_DEFAULT_RATE_PER_MIN),
    dailyCap: String(share?.daily_message_cap ?? SHARE_DEFAULT_DAILY_CAP),
  };
}

function intInRange(value: string, min: number, max: number): number | null {
  if (!/^\d+$/.test(value.trim())) return null;
  const n = Number(value);
  return n >= min && n <= max ? n : null;
}

export type ShareFormResult =
  { ok: true; input: ShareUpdateInput } | { ok: false; field: keyof ShareFormState; error: string };

/** Validate the form and build the `PUT /share` body (`enabled` is set separately). */
export function toShareInput(form: ShareFormState): ShareFormResult {
  const title = form.title.trim();
  if (!title) return { ok: false, field: "title", error: "Give the assistant a title." };
  if (title.length > SHARE_TITLE_MAX)
    return { ok: false, field: "title", error: `Use at most ${SHARE_TITLE_MAX} characters.` };
  const welcome = form.welcome.trim();
  if (welcome.length > SHARE_WELCOME_MAX)
    return { ok: false, field: "welcome", error: `Use at most ${SHARE_WELCOME_MAX} characters.` };
  const starters = form.starters
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
  if (starters.length > SHARE_MAX_STARTERS)
    return {
      ok: false,
      field: "starters",
      error: `Add at most ${SHARE_MAX_STARTERS} starter questions.`,
    };
  if (starters.some((s) => s.length > SHARE_STARTER_MAX))
    return {
      ok: false,
      field: "starters",
      error: `Keep each starter under ${SHARE_STARTER_MAX} characters.`,
    };
  if (!HEX_COLOR_PATTERN.test(form.accent))
    return { ok: false, field: "accent", error: "Use a color like #4f46e5." };
  const rate = intInRange(form.ratePerMin, SHARE_MIN_RATE_PER_MIN, SHARE_MAX_RATE_PER_MIN);
  if (rate === null)
    return {
      ok: false,
      field: "ratePerMin",
      error: `Use a whole number from ${SHARE_MIN_RATE_PER_MIN} to ${SHARE_MAX_RATE_PER_MIN}.`,
    };
  const cap = intInRange(form.dailyCap, SHARE_MIN_DAILY_CAP, SHARE_MAX_DAILY_CAP);
  if (cap === null)
    return {
      ok: false,
      field: "dailyCap",
      error: `Use a whole number from ${SHARE_MIN_DAILY_CAP} to ${SHARE_MAX_DAILY_CAP}.`,
    };
  return {
    ok: true,
    input: {
      title,
      welcome_message: welcome,
      starter_questions: starters,
      accent_color: form.accent.toLowerCase(),
      rate_limit_per_min: rate,
      daily_message_cap: cap,
    },
  };
}
