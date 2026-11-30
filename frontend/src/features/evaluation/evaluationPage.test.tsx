import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { routes } from "@/app/routes";
import { cases, dataset, makeRun, results } from "@/features/evaluation/testFixtures";
import { presets } from "@/features/pipelines/testFixtures";
import { downloadText } from "@/lib/download";
import { tokenStorage } from "@/services/tokenStorage";
import { useAuthStore } from "@/stores/authStore";
import { knowledgeBase, project, user } from "@/test/fixtures";
import { json, mockApi, renderRoutes } from "@/test/utils";
import type { FlowSummary, FlowVersion } from "@/types/api";
import type { EvalRun } from "@/types/evaluation";

vi.mock("@/lib/download", () => ({ downloadText: vi.fn() }));

const NOW = "2026-12-01T10:00:00Z";

const flow: FlowSummary = {
  id: "f1",
  name: "Support bot",
  description: "",
  latest_version: 2,
  node_count: 4,
  updated_at: NOW,
};

const versions: FlowVersion[] = [2, 1].map((version) => ({
  id: `v${version}`,
  flow_id: "f1",
  version,
  graph: { schema_version: 1, nodes: [], edges: [] } as unknown as FlowVersion["graph"],
  note: version === 2 ? "tuned prompt" : "",
  created_by: null,
  created_at: NOW,
}));

beforeEach(() => {
  tokenStorage.set("tok");
  useAuthStore.setState({ token: "tok", user: null });
  vi.mocked(downloadText).mockClear();
});

function mockEvaluation(extra: Parameters<typeof mockApi>[0] = {}, runs: EvalRun[] = []) {
  return mockApi({
    "GET /auth/me": () => json(user),
    "GET /projects/p1": () => json(project),
    "GET /projects/p1/eval-datasets": () => json({ items: [dataset] }),
    "GET /projects/p1/eval-datasets/ds1/cases": () => json({ items: cases }),
    "GET /projects/p1/eval-runs": () => json({ items: runs }),
    "GET /projects/p1/eval-runs/r1": () => json(runs.find((r) => r.id === "r1") ?? makeRun()),
    "GET /projects/p1/eval-runs/r1/results": () => json({ items: results }),
    "GET /projects/p1/flows": () => json({ items: [flow] }),
    "GET /projects/p1/flows/f1/versions": () => json({ items: versions }),
    "GET /projects/p1/pipelines": () => json({ items: [] }),
    "GET /pipeline-presets": () => json({ items: presets }),
    "GET /projects/p1/knowledge-bases": () => json({ items: [knowledgeBase] }),
    ...extra,
  });
}

describe("evaluation page", () => {
  it("lists datasets and cases, and creates a dataset", async () => {
    const created = { ...dataset, id: "ds2", name: "Smoke", case_count: 0 };
    const { calls } = mockEvaluation({
      "POST /projects/p1/eval-datasets": () => json(created, 201),
      "GET /projects/p1/eval-datasets/ds2/cases": () => json({ items: [] }),
    });
    renderRoutes(routes, "/projects/p1/evaluation");

    expect(await screen.findByRole("heading", { level: 1, name: "Evaluation" })).toBeVisible();
    const table = await screen.findByRole("table", { name: "Cases" });
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(within(table).getByText("How many vacation days?")).toBeInTheDocument();
    expect(within(table).getByText("remote.md")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "New dataset" }));
    const dialog = await screen.findByRole("dialog", { name: "New dataset" });
    await userEvent.type(within(dialog).getByLabelText("Name"), "Smoke");
    await userEvent.click(within(dialog).getByRole("button", { name: "Create" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      name: "Smoke",
      description: "",
    });
  });

  it("adds and deletes a case", async () => {
    const { calls } = mockEvaluation({
      "POST /projects/p1/eval-datasets/ds1/cases": ({ body }) =>
        json({ ...cases[0], id: "c3", ...(body as object) }, 201),
      "DELETE /projects/p1/eval-datasets/ds1/cases/c2": () => json(null, 204),
    });
    renderRoutes(routes, "/projects/p1/evaluation");
    await screen.findByRole("table", { name: "Cases" });

    await userEvent.click(screen.getByRole("button", { name: "Add case" }));
    const dialog = await screen.findByRole("dialog", { name: "Add case" });
    await userEvent.type(within(dialog).getByLabelText("Question"), "Is there a pension?");
    await userEvent.type(within(dialog).getByLabelText("Expected sources"), "pension.pdf, faq.md");
    await userEvent.click(within(dialog).getByRole("button", { name: "Add case" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      question: "Is there a pension?",
      expected_answer: null,
      expected_sources: ["pension.pdf", "faq.md"],
      metadata: {},
    });

    await userEvent.click(screen.getByRole("button", { name: "Delete case 2" }));
    const confirm = await screen.findByRole("dialog", { name: "Delete case" });
    await userEvent.click(within(confirm).getByRole("button", { name: "Delete" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "DELETE" && c.path.endsWith("/cases/c2"))).toBe(true),
    );
  });

  it("imports a CSV file with validation messages and exports JSON", async () => {
    const exported = { name: "Handbook QA", description: "HR questions", cases: [] };
    const { calls } = mockEvaluation({
      "POST /projects/p1/eval-datasets/ds1/import": () => json({ imported: 2 }),
      "GET /projects/p1/eval-datasets/ds1/export": () => json(exported),
    });
    renderRoutes(routes, "/projects/p1/evaluation");
    await screen.findByRole("table", { name: "Cases" });

    await userEvent.click(screen.getByRole("button", { name: "Import" }));
    const dialog = await screen.findByRole("dialog", { name: "Import cases" });
    const csv = "question,expected_sources\nQ1,a.pdf\n,b.pdf\nQ3,\n";
    await userEvent.upload(
      within(dialog).getByLabelText("Import file"),
      new File([csv], "cases.csv", { type: "text/csv" }),
    );
    expect(await within(dialog).findByText(/2 valid cases, 1 problem/)).toBeInTheDocument();
    expect(
      within(within(dialog).getByRole("list", { name: "Import problems" })).getByText(
        "Row 2: question is required.",
      ),
    ).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "Replace existing cases" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Import 2 cases" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.find((c) => c.path.endsWith("/import"))?.body).toEqual({
      cases: [
        { question: "Q1", expected_answer: null, expected_sources: ["a.pdf"], metadata: {} },
        { question: "Q3", expected_answer: null, expected_sources: [], metadata: {} },
      ],
      replace: true,
    });

    await userEvent.click(screen.getByRole("button", { name: "Export JSON" }));
    await waitFor(() =>
      expect(downloadText).toHaveBeenCalledWith(
        "handbook-qa.eval.json",
        `${JSON.stringify(exported, null, 2)}\n`,
        "application/json",
      ),
    );
  });

  it("starts an evaluation from the run dialog with the chosen target", async () => {
    const queued = makeRun({ id: "r2", status: "queued", completed: 0, summary: null });
    const { calls } = mockEvaluation({
      "POST /projects/p1/eval-runs": () => json(queued, 202),
      "GET /projects/p1/eval-runs/r2": () => json(queued),
      "GET /projects/p1/eval-runs/r2/results": () => json({ items: [] }),
    });
    renderRoutes(routes, "/projects/p1/evaluation");
    await screen.findByRole("table", { name: "Cases" });

    await userEvent.click(screen.getByRole("button", { name: "Run evaluation" }));
    const dialog = await screen.findByRole("dialog", { name: "Run evaluation" });
    expect(within(dialog).getByRole("combobox", { name: "Flow" })).toHaveValue("f1");
    await within(dialog).findByRole("option", { name: "v2 — tuned prompt" });
    await userEvent.selectOptions(within(dialog).getByLabelText("Version"), "2");
    await userEvent.clear(within(dialog).getByLabelText("Top k"));
    await userEvent.type(within(dialog).getByLabelText("Top k"), "3");
    const judge = within(dialog).getByRole("checkbox", { name: "Use an LLM judge" });
    expect(judge).toHaveAccessibleDescription(/Needs a Gemini key/);
    await userEvent.click(judge);
    await userEvent.click(within(dialog).getByRole("button", { name: "Start evaluation" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(
      calls.find((c) => c.method === "POST" && c.path === "/projects/p1/eval-runs")?.body,
    ).toEqual({
      dataset_id: "ds1",
      target: { kind: "flow", flow_id: "f1", version: 2 },
      config: { top_k: 3, judge: true },
    });
    // The new run's report opens on the Runs tab.
    const report = await screen.findByRole("region", { name: "Run report" });
    expect(within(report).getByText("queued")).toBeInTheDocument();
    expect(within(report).getByRole("button", { name: /Cancel/ })).toBeInTheDocument();
    expect(
      within(report).getByRole("progressbar", { name: "Evaluation progress" }),
    ).toHaveAttribute("aria-valuetext", "0 of 2 cases");
  });

  it("evaluates a preset pipeline against a knowledge base", async () => {
    const { calls } = mockEvaluation({
      "POST /projects/p1/eval-runs": () => json(makeRun({ id: "r2", status: "queued" }), 202),
      "GET /projects/p1/eval-runs/r2": () => json(makeRun({ id: "r2" })),
      "GET /projects/p1/eval-runs/r2/results": () => json({ items: [] }),
    });
    renderRoutes(routes, "/projects/p1/evaluation");
    await screen.findByRole("table", { name: "Cases" });
    await userEvent.click(screen.getByRole("button", { name: "Run evaluation" }));
    const dialog = await screen.findByRole("dialog", { name: "Run evaluation" });
    await userEvent.click(within(dialog).getByRole("radio", { name: "Code pipeline" }));
    await within(dialog).findByRole("option", { name: presets[1].name });
    await userEvent.selectOptions(
      within(dialog).getByLabelText("Pipeline"),
      `preset:${presets[1].id}`,
    );
    expect(within(dialog).getByLabelText("Knowledge base")).toHaveValue("kb1");
    await userEvent.click(within(dialog).getByRole("button", { name: "Start evaluation" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      dataset_id: "ds1",
      target: { kind: "pipeline", spec: presets[1].spec, knowledge_base_id: "kb1" },
      config: { top_k: 5, judge: false },
    });
  });

  it("renders the run report: metric cards, errors as errors, case details and re-run", async () => {
    const rerun = makeRun({
      id: "r3",
      status: "queued",
      total: 1,
      completed: 0,
      summary: null,
      rerun_of: "r1",
    });
    const { calls } = mockEvaluation(
      {
        "POST /projects/p1/eval-runs/r1/rerun-failed": () => json(rerun, 202),
        "GET /projects/p1/eval-runs/r3": () => json(rerun),
        "GET /projects/p1/eval-runs/r3/results": () => json({ items: [] }),
      },
      // Re-run is offered only when a case errored (the backend never re-runs low scores).
      [makeRun({ failed: 1 })],
    );
    renderRoutes(routes, "/projects/p1/evaluation?dataset=ds1&tab=runs&run=r1");

    const report = await screen.findByRole("region", { name: "Run report" });
    expect(within(report).getByRole("heading", { name: "Support bot v2" })).toBeInTheDocument();
    const metrics = within(report).getByRole("list", { name: "Metrics" });
    const cards = within(metrics).getAllByRole("listitem");
    expect(cards.map((card) => within(card).getByRole("heading").textContent)).toEqual([
      "Hit rate@5",
      "MRR",
      "Token F1",
      "Judge: faithfulness",
    ]);
    expect(within(cards[0]).getByText("0.50")).toBeInTheDocument();
    expect(within(cards[0]).getByText(/mean over 2 cases/)).toBeInTheDocument();
    expect(within(cards[0]).getByText(/Did any of the top-k retrieved chunks/)).toBeInTheDocument();
    // An all-errors metric is shown as an error, never as 0.
    expect(within(cards[3]).getByText("error")).toBeInTheDocument();
    expect(within(cards[3]).getByText("All 2 measurements failed")).toBeInTheDocument();
    expect(within(cards[3]).queryByText(/0\.00/)).not.toBeInTheDocument();
    expect(within(report).getAllByText("1.50 s").length).toBeGreaterThan(0);

    const table = await within(report).findByRole("table", { name: "Case results" });
    const rows = within(table).getAllByRole("row");
    expect(within(rows[1]).getByText("pass")).toBeInTheDocument();
    expect(within(rows[2]).getByText("fail")).toBeInTheDocument();

    await userEvent.click(within(table).getByRole("button", { name: "Show details for case 1" }));
    const detail = within(table).getByRole("region", { name: "Case 1 details" });
    expect(within(detail).getByText("Employees get 25 vacation days.")).toBeInTheDocument();
    expect(within(detail).getByText("25 days")).toBeInTheDocument();
    const retrieved = within(detail).getByRole("list", { name: "Retrieved sources" });
    const [first, second] = within(retrieved).getAllByRole("listitem");
    expect(within(first).getByText("expected")).toBeInTheDocument();
    expect(within(second).queryByText("expected")).not.toBeInTheDocument();
    expect(
      within(within(detail).getByRole("list", { name: "Expected sources" })).getByText("found"),
    ).toBeInTheDocument();
    expect(
      within(detail).getByText("No judge model configured (add a Gemini key)"),
    ).toBeInTheDocument();
    expect(within(detail).getByRole("link", { name: /Open run trace/ })).toHaveAttribute(
      "href",
      "/projects/p1/runs/run-123",
    );

    await userEvent.click(within(table).getByRole("button", { name: "Show details for case 2" }));
    const detail2 = within(table).getByRole("region", { name: "Case 2 details" });
    expect(within(detail2).getByText("missed")).toBeInTheDocument();
    expect(within(detail2).queryByRole("link", { name: /Open run trace/ })).not.toBeInTheDocument();

    await userEvent.click(within(report).getByRole("button", { name: /Re-run failed/ }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.path.endsWith("/r1/rerun-failed"))).toBe(
        true,
      ),
    );
    expect(
      await screen.findByText(/re-run of failed cases/, {}, { timeout: 3000 }),
    ).toBeInTheDocument();
  });

  it("cancels an active run", async () => {
    const running = makeRun({ status: "running", completed: 1, summary: null });
    let current = running;
    const { calls } = mockEvaluation(
      {
        "GET /projects/p1/eval-runs/r1": () => json(current),
        "POST /projects/p1/eval-runs/r1/cancel": () => {
          current = { ...running, status: "cancelled" };
          return json(current);
        },
      },
      [running],
    );
    renderRoutes(routes, "/projects/p1/evaluation?dataset=ds1&tab=runs&run=r1");
    const report = await screen.findByRole("region", { name: "Run report" });
    expect(within(report).getByText("Scores appear when the run finishes.")).toBeInTheDocument();
    await userEvent.click(within(report).getByRole("button", { name: /Cancel/ }));
    expect(await within(report).findByText("cancelled")).toBeInTheDocument();
    expect(calls.some((c) => c.path.endsWith("/r1/cancel"))).toBe(true);
    expect(within(report).getByRole("button", { name: /Re-run failed/ })).toBeInTheDocument();
  });

  it("compares two runs with metric deltas", async () => {
    const older = makeRun({
      id: "r0",
      target_label: "Baseline v1",
      created_at: "2026-11-30T10:00:00Z",
    });
    const newer = makeRun({
      summary: {
        ...older.summary!,
        metrics: {
          ...older.summary!.metrics,
          "hit_rate@5": { mean: 1, count: 2, errors: 0 },
          mrr: { mean: 0.2, count: 2, errors: 0 },
        },
        latency_p95_ms: 1000,
      },
    });
    mockEvaluation({}, [newer, older]);
    renderRoutes(routes, "/projects/p1/evaluation?dataset=ds1&tab=runs");
    const comparison = await screen.findByRole("table", { name: "Run comparison" });
    expect(screen.getByLabelText("Baseline run")).toHaveValue("r0");
    expect(screen.getByLabelText("Compared run")).toHaveValue("r1");
    const hit = within(comparison).getByRole("row", { name: /Hit rate@5/ });
    expect(within(hit).getByText("+0.50")).toHaveClass("text-success");
    const mrr = within(comparison).getByRole("row", { name: /MRR/ });
    expect(within(mrr).getByText("−0.05")).toHaveClass("text-danger");
    const judge = within(comparison).getByRole("row", { name: /Judge: faithfulness/ });
    expect(within(judge).getAllByText("—")).toHaveLength(3);
    const p95 = within(comparison).getByRole("row", { name: /Latency p95/ });
    expect(within(p95).getByText("−500 ms")).toHaveClass("text-success");
  });
});
