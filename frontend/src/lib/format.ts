/** Display formatting helpers. Unknown values render as an em dash, never a fake number. */

const UNKNOWN = "—";
const BYTE_UNITS = ["B", "KB", "MB", "GB"] as const;
const BYTES_PER_UNIT = 1024;
const MS_PER_SECOND = 1000;

/** Human-readable byte size. */
export function formatBytes(bytes: number): string {
  let value = bytes;
  let unit = 0;
  while (value >= BYTES_PER_UNIT && unit < BYTE_UNITS.length - 1) {
    value /= BYTES_PER_UNIT;
    unit += 1;
  }
  return `${unit === 0 ? value : value.toFixed(1)} ${BYTE_UNITS[unit]}`;
}

/** Duration in ms or s. */
export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return UNKNOWN;
  return ms < MS_PER_SECOND ? `${Math.round(ms)} ms` : `${(ms / MS_PER_SECOND).toFixed(2)} s`;
}

/** Integer count (tokens etc.). */
export function formatCount(value: number | null | undefined): string {
  return value === null || value === undefined ? UNKNOWN : value.toLocaleString();
}

/** USD cost; null means the provider did not report it. */
export function formatCost(value: number | null | undefined): string {
  return value === null || value === undefined ? UNKNOWN : `$${value.toFixed(4)}`;
}

/** Similarity score with fixed precision. */
export function formatScore(score: number): string {
  return score.toFixed(3);
}

/** Localized date-time. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return UNKNOWN;
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? UNKNOWN : date.toLocaleString();
}

/** Truncate long text with an ellipsis. */
export function truncate(text: string, max: number): string {
  return text.length <= max ? text : `${text.slice(0, max - 1)}…`;
}
