/** Monitoring display helpers. Unknown values render as an em dash, never a fake zero. */

import type { MonitoringBucket } from "@/types/monitoring";

export const UNKNOWN = "—";

/** Latency: ms below one second, seconds above. */
export function formatLatency(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return UNKNOWN;
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(ms < 10_000 ? 2 : 1)} s`;
}

/** Compact token count: 950, 1.2k, 3.4M. */
export function formatTokens(value: number | null | undefined): string {
  if (value === null || value === undefined) return UNKNOWN;
  if (value < 1000) return String(Math.round(value));
  if (value < 1_000_000) return `${(value / 1000).toFixed(value < 10_000 ? 1 : 0)}k`;
  return `${(value / 1_000_000).toFixed(value < 10_000_000 ? 1 : 0)}M`;
}

/** USD cost; null means no provider reported one (never shown as $0). */
export function formatCostUsd(value: number | null | undefined): string {
  if (value === null || value === undefined) return UNKNOWN;
  return `$${value.toFixed(value > 0 && value < 0.01 ? 4 : 2)}`;
}

/** Fraction 0-1 as a percentage. */
export function formatPercent(fraction: number | null | undefined): string {
  if (fraction === null || fraction === undefined) return UNKNOWN;
  const pct = fraction * 100;
  return `${pct === 0 || pct >= 10 ? pct.toFixed(0) : pct.toFixed(1)}%`;
}

/** Axis label for a bucket start (local time). */
export function formatBucketLabel(iso: string, bucket: MonitoringBucket): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return UNKNOWN;
  return bucket === "hour"
    ? date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString([], { month: "short", day: "numeric" });
}

/** Full label for tooltips and tables. */
export function formatBucketTitle(iso: string, bucket: MonitoringBucket): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return UNKNOWN;
  return bucket === "hour"
    ? date.toLocaleString([], {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : date.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
}
