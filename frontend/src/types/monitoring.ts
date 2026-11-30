/** Monitoring API contract (docs/v0.4-plan.md, Contract M). */

export type MonitoringWindow = "24h" | "7d" | "30d";
export type MonitoringSource = "flow" | "playground" | "deployment" | "evaluation";
export type MonitoringBucket = "hour" | "day";

export interface MonitoringTotals {
  runs: number;
  succeeded: number;
  failed: number;
  cancelled: number;
  running: number;
  /** Fraction 0-1. */
  error_rate: number;
  p50_ms: number | null;
  p95_ms: number | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  /** null when no provider reported a cost (never 0). */
  cost_usd: number | null;
}

export interface MonitoringBucketPoint {
  bucket_start: string;
  runs: number;
  failed: number;
  p50_ms: number | null;
  p95_ms: number | null;
  total_tokens: number;
  cost_usd: number | null;
}

export interface SourceBreakdown {
  source: MonitoringSource;
  runs: number;
  failed: number;
  p95_ms: number | null;
}

export interface FlowBreakdown {
  flow_id: string;
  flow_name: string;
  runs: number;
  failed: number;
  p95_ms: number | null;
  total_tokens: number;
}

export interface DeploymentBreakdown {
  deployment_id: string;
  name: string;
  slug: string;
  invocations: number;
  failed: number;
  p95_ms: number | null;
  last_invoked_at: string | null;
}

export interface NodeTypeBreakdown {
  node_type: string;
  executions: number;
  failed: number;
  p95_ms: number | null;
}

export interface TopError {
  code: string;
  message: string;
  count: number;
  last_seen: string;
  sample_run_id: string | null;
}

export interface FeedbackSummary {
  up: number;
  down: number;
  rated: number;
  total_answers: number;
}

export interface MonitoringSummary {
  window: MonitoringWindow;
  from: string;
  to: string;
  bucket: MonitoringBucket;
  totals: MonitoringTotals;
  timeseries: MonitoringBucketPoint[];
  by_source: SourceBreakdown[];
  by_flow: FlowBreakdown[];
  by_deployment: DeploymentBreakdown[];
  node_types: NodeTypeBreakdown[];
  top_errors: TopError[];
  feedback: FeedbackSummary;
}

export interface MonitoringFailure {
  run_id: string;
  source: MonitoringSource;
  flow_id: string | null;
  flow_name: string | null;
  deployment_id: string | null;
  status: string;
  error: { code: string; message: string } | null;
  created_at: string;
  duration_ms: number | null;
}

export interface MonitoringFilter {
  window: MonitoringWindow;
  source?: MonitoringSource;
}
