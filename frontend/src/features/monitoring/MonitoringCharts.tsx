import { ChartFrame } from "@/features/monitoring/ChartFrame";
import { lineSegments, niceCeil, roundedTopRect } from "@/features/monitoring/chartScale";
import {
  formatBucketLabel,
  formatBucketTitle,
  formatLatency,
  formatTokens,
} from "@/features/monitoring/format";
import type { MonitoringBucket, MonitoringBucketPoint } from "@/types/monitoring";

const RUNS_COLOR = "var(--series-1)";
const FAILED_COLOR = "var(--viz-fail)";
const P50_COLOR = "var(--series-1)";
const P95_COLOR = "var(--series-2)";
const GAP = 2;
const RADIUS = 4;
const MAX_BAR = 28;

interface ChartProps {
  points: MonitoringBucketPoint[];
  bucket: MonitoringBucket;
}

/** Runs per bucket as bars: successful portion with the failed portion stacked on top. */
export function RunsOverTimeChart({ points, bucket }: ChartProps) {
  const totalRuns = points.reduce((sum, p) => sum + p.runs, 0);
  const totalFailed = points.reduce((sum, p) => sum + p.failed, 0);
  const peak = Math.max(0, ...points.map((p) => p.runs));
  const yTop = niceCeil(peak, 4);
  const per = bucket === "hour" ? "hour" : "day";

  return (
    <ChartFrame
      title="Runs over time"
      ariaLabel={`Runs per ${per}: ${totalRuns} runs in total, ${totalFailed} failed, peak ${peak} in one ${per}.`}
      shortLabels={points.map((p) => formatBucketLabel(p.bucket_start, bucket))}
      yTop={yTop}
      formatY={(v) => String(Math.round(v))}
      legend={[
        { label: "Succeeded / other", color: RUNS_COLOR },
        { label: "Failed", color: FAILED_COLOR },
      ]}
      tooltipTitle={(i) => formatBucketTitle(points[i].bucket_start, bucket)}
      tooltipRows={(i) => [
        { label: "Runs", color: RUNS_COLOR, value: String(points[i].runs) },
        { label: "Failed", color: FAILED_COLOR, value: String(points[i].failed) },
      ]}
      tableRowLabels={points.map((p) => formatBucketTitle(p.bucket_start, bucket))}
      tableColumns={[
        { header: "Runs", cells: points.map((p) => String(p.runs)) },
        { header: "Failed", cells: points.map((p) => String(p.failed)) },
      ]}
    >
      {(g) =>
        points.map((p, i) => {
          if (p.runs <= 0) return null;
          const w = Math.max(2, Math.min(MAX_BAR, g.band * 0.6));
          const x = g.x(i) - w / 2;
          const failed = Math.min(p.failed, p.runs);
          const ok = p.runs - failed;
          const yTopAll = g.y(p.runs);
          const yBoundary = g.y(ok);
          const failedHeight = Math.max(0, yBoundary - yTopAll - (ok > 0 ? GAP : 0));
          return (
            <g key={p.bucket_start}>
              {ok > 0 ? (
                <path
                  d={roundedTopRect(x, yBoundary, w, g.bottom - yBoundary, failed > 0 ? 0 : RADIUS)}
                  fill={RUNS_COLOR}
                />
              ) : null}
              {failed > 0 ? (
                <path d={roundedTopRect(x, yTopAll, w, failedHeight, RADIUS)} fill={FAILED_COLOR} />
              ) : null}
            </g>
          );
        })
      }
    </ChartFrame>
  );
}

/** p50 and p95 latency per bucket as two lines (gaps where a bucket has no finished runs). */
export function LatencyChart({ points, bucket }: ChartProps) {
  const p50 = points.map((p) => p.p50_ms);
  const p95 = points.map((p) => p.p95_ms);
  const known = [...p50, ...p95].filter((v): v is number => v !== null);
  const peak = known.length ? Math.max(...known) : 0;
  const yTop = niceCeil(peak, 100);
  const summary = known.length
    ? `Latency per ${bucket}: peak p95 ${formatLatency(Math.max(...p95.filter((v): v is number => v !== null), 0))}.`
    : "No finished runs, so no latency data.";

  return (
    <ChartFrame
      title="Latency (p50 / p95)"
      ariaLabel={summary}
      shortLabels={points.map((p) => formatBucketLabel(p.bucket_start, bucket))}
      yTop={yTop}
      formatY={(v) => formatLatency(v)}
      legend={[
        { label: "p50", color: P50_COLOR },
        { label: "p95", color: P95_COLOR },
      ]}
      tooltipTitle={(i) => formatBucketTitle(points[i].bucket_start, bucket)}
      tooltipRows={(i) => [
        { label: "p50", color: P50_COLOR, value: formatLatency(points[i].p50_ms) },
        { label: "p95", color: P95_COLOR, value: formatLatency(points[i].p95_ms) },
      ]}
      tableRowLabels={points.map((p) => formatBucketTitle(p.bucket_start, bucket))}
      tableColumns={[
        { header: "p50", cells: p50.map((v) => formatLatency(v)) },
        { header: "p95", cells: p95.map((v) => formatLatency(v)) },
        { header: "Tokens", cells: points.map((p) => formatTokens(p.total_tokens)) },
      ]}
    >
      {(g) =>
        [
          { values: p95, color: P95_COLOR, name: "p95" },
          { values: p50, color: P50_COLOR, name: "p50" },
        ].map((series) => (
          <g key={series.name}>
            {lineSegments(series.values).map((segment) =>
              segment.length > 1 ? (
                <polyline
                  key={segment[0].index}
                  points={segment.map((pt) => `${g.x(pt.index)},${g.y(pt.value)}`).join(" ")}
                  fill="none"
                  stroke={series.color}
                  strokeWidth={2}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
              ) : null,
            )}
            {lineSegments(series.values)
              .flat()
              .map((pt) => (
                <circle
                  key={pt.index}
                  cx={g.x(pt.index)}
                  cy={g.y(pt.value)}
                  r={points.length > 40 ? 0 : 3}
                  fill={series.color}
                  stroke="var(--viz-surface)"
                  strokeWidth={2}
                />
              ))}
          </g>
        ))
      }
    </ChartFrame>
  );
}
