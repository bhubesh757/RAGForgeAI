/** Parse the user's metadata filter text into the `{key: value}` exact-match object the API expects. */

import type { MetadataFilter } from "@/types/api";

export type MetadataFilterResult =
  { ok: true; value: MetadataFilter | undefined } | { ok: false; error: string };

/** Empty text means "no filter". Values must be strings, numbers or booleans. */
export function parseMetadataFilter(text: string): MetadataFilterResult {
  if (text.trim() === "") return { ok: true, value: undefined };
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    return { ok: false, error: 'Metadata filter must be JSON, e.g. {"source": "handbook"}.' };
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    return { ok: false, error: "Metadata filter must be a JSON object." };
  }
  const filter: MetadataFilter = {};
  for (const [key, value] of Object.entries(parsed)) {
    if (typeof value !== "string" && typeof value !== "number" && typeof value !== "boolean") {
      return { ok: false, error: `Filter value for "${key}" must be a string, number or boolean.` };
    }
    filter[key] = value;
  }
  return { ok: true, value: Object.keys(filter).length > 0 ? filter : undefined };
}
