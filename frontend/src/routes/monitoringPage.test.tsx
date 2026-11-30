import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { MonitoringPage } from "@/routes/MonitoringPage";
import { json, mockApi, renderRoutes } from "@/test/utils";
import type { MonitoringSummary } from "@/types/monitoring";

const totals = {
  runs: 42,
  succeeded: 38,
  failed: 4,
  cancelled: 0,
  running: 0,
  error_rate: 0.0952,
  p50_ms: 420,
  p95_ms: 1800,
  prompt_tokens: 9000,
  completion_tokens: 3000,
  total_tokens: 12_000,
  cost_usd: null,
};

function summary(overrides: Partial<MonitoringSummary> = {}): MonitoringSummary {
  return {
    window: "24h",
    from: "2026-11-30T12:00:00Z",
    to: "2026-12-01T12:00:00Z",
    bucket: "hour",
    totals,
    timeseries: [
      {
        bucket_start: "2026-12-01T10:00:00Z",
        runs: 5,
        failed: 1,
        p50_ms: 400,
        p95_ms: 900,
        total_tokens: 100,
        cost_usd: null,
      },
      {
        bucket_start: "2026-12-01T11:00:00Z",
        runs: 0,
        failed: 0,
        p50_ms: null,
        p95_ms: null,
        total_tokens: 0,
        cost_usd: null,
      },
    ],
    by_source: [{ source: "flow", runs: 30, failed: 3, p95_ms: 2000 }],
    by_flow: [
      {
        flow_id: "f1",
        flow_name: "Support bot",
        runs: 30,
        failed: 3,
        p95_ms: 2000,
        total_tokens: 8000,
      },
    ],
    by_deployment: [
      {
        deployment_id: "d1",
        name: "Public API",
        slug: "public-api",
        invocations: 12,
        failed: 1,
        p95_ms: 700,
        last_invoked_at: null,
      },
    ],
    node_types: [{ node_type: "llm.chat", executions: 40, failed: 2, p95_ms: 1500 }],
    top_errors: [
      {
        code: "provider_error",
        message: "Rate limited",
        count: 3,
        last_seen: "2026-12-01T11:00:00Z",
        sample_run_id: "abcdef1234",
      },
    ],
    feedback: { up: 7, down: 2, rated: 9, total_answers: 20 },
    ...overrides,
  };
}

const failure = {
  run_id: "run99999",
  source: "flow",
  flow_id: "f1",
  flow_name: "Support bot",
  deployment_id: null,
  status: "failed",
  error: { code: "node_failed", message: "LLM timeout" },
  created_at: "2026-12-01T11:00:00Z",
  duration_ms: 3000,
};

function setup(data: MonitoringSummary = summary()) {
  const api = mockApi({
    "GET /projects/p1/monitoring/summary": () => json(data),
    "GET /projects/p1/monitoring/failures": () => json({ items: [failure] }),
  });
  renderRoutes(
    [{ path: "/projects/:projectId/monitoring", element: <MonitoringPage /> }],
    "/projects/p1/monitoring",
  );
  return api;
}

describe("MonitoringPage", () => {
  it("renders KPIs, charts, tables, errors, failures and feedback", async () => {
    setup();
    expect(screen.getByRole("heading", { level: 1, name: "Monitoring" })).toBeInTheDocument();
    const kpis = await screen.findByRole("region", { name: "Key metrics" });
    expect(within(kpis).getByText("42")).toBeInTheDocument();
    expect(within(kpis).getByText("9.5%")).toBeInTheDocument();
    expect(within(kpis).getByText("420 ms")).toBeInTheDocument();
    expect(within(kpis).getByText("1.80 s")).toBeInTheDocument();
    expect(within(kpis).getByText("12k")).toBeInTheDocument();
    // null cost: dash plus hint, never $0
    expect(within(kpis).getByText("—")).toBeInTheDocument();
    expect(within(kpis).getByText("Not reported by providers")).toBeInTheDocument();
    expect(within(kpis).queryByText(/\$0/)).not.toBeInTheDocument();

    expect(
      screen.getByRole("img", { name: /Runs per hour: 5 runs in total, 1 failed/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Latency per hour/ })).toBeInTheDocument();

    expect(screen.getByRole("link", { name: "Support bot" })).toHaveAttribute(
      "href",
      "/projects/p1/flows/f1",
    );
    expect(screen.getByRole("table", { name: "By node type" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "By deployment" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open sample run abcdef12/ })).toHaveAttribute(
      "href",
      "/projects/p1/runs/abcdef1234",
    );
    expect(await screen.findByRole("link", { name: "run99999" })).toHaveAttribute(
      "href",
      "/projects/p1/runs/run99999",
    );
    expect(screen.getByText(/9 of 20 answers/)).toBeInTheDocument();
    expect(screen.getByText(/Last updated/)).toBeInTheDocument();
  });

  it("shows an empty state for a project with no runs", async () => {
    setup(
      summary({
        totals: {
          ...totals,
          runs: 0,
          succeeded: 0,
          failed: 0,
          error_rate: 0,
          p50_ms: null,
          p95_ms: null,
          total_tokens: 0,
        },
        timeseries: [],
      }),
    );
    expect(await screen.findByText("No runs in this window")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Key metrics" })).not.toBeInTheDocument();
  });

  it("refetches with the selected window and source", async () => {
    const { calls } = setup();
    await screen.findByRole("region", { name: "Key metrics" });
    await userEvent.selectOptions(screen.getByLabelText("Time window"), "7d");
    await waitFor(() =>
      expect(
        calls.some((c) => c.path.endsWith("/summary") && c.url.searchParams.get("window") === "7d"),
      ).toBe(true),
    );
    await userEvent.selectOptions(screen.getByLabelText("Filter by source"), "deployment");
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.path.endsWith("/summary") &&
            c.url.searchParams.get("window") === "7d" &&
            c.url.searchParams.get("source") === "deployment",
        ),
      ).toBe(true),
    );
    const first = calls.find((c) => c.path.endsWith("/summary"));
    expect(first?.url.searchParams.get("window")).toBe("24h");
    expect(first?.url.searchParams.has("source")).toBe(false);
  });
});
