/**
 * v0.4: build an evaluation dataset, evaluate a code pipeline preset against it (worker job),
 * read the report, then open the Monitoring dashboard.
 *
 * Uses accessible roles/labels only (see docs/testing.md, "E2E selector contract").
 */
import { expect, test, type Page } from "@playwright/test";

import {
  INDEXING_TIMEOUT_MS,
  KB_FIXTURE_FILE,
  KB_FIXTURE_NAME,
  PLAYGROUND_QUESTION,
  RUN_TIMEOUT_MS,
  TEST_PASSWORD,
  uniqueSuffix,
} from "../support/constants";

const suffix = uniqueSuffix();

async function openSection(page: Page, section: string): Promise<void> {
  await page.getByRole("navigation").getByRole("link", { name: section }).click();
  await expect(page.getByRole("heading", { name: section, level: 1 })).toBeVisible();
}

test("evaluation studio and monitoring dashboard", async ({ page }) => {
  await test.step("register, create a project and an indexed knowledge base", async () => {
    await page.goto("/register");
    await page.getByLabel("Name", { exact: true }).fill(`e2e eval ${suffix}`);
    await page.getByLabel("Email").fill(`e2e-eval-${suffix}@example.com`);
    await page.getByLabel("Password", { exact: true }).fill(TEST_PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { name: "Projects", level: 1 })).toBeVisible();

    await page.getByRole("button", { name: "New project" }).first().click();
    const projectDialog = page.getByRole("dialog", { name: "New project" });
    await projectDialog.getByLabel("Name").fill(`Eval ${suffix}`);
    await projectDialog.getByRole("button", { name: "Create" }).click();

    await openSection(page, "Knowledge bases");
    await page.getByRole("button", { name: "New knowledge base" }).first().click();
    const kbDialog = page.getByRole("dialog", { name: "New knowledge base" });
    await kbDialog.getByLabel("Name").fill(`Eval KB ${suffix}`);
    await kbDialog.getByRole("button", { name: "Create" }).click();
    await page.getByLabel("Upload document").setInputFiles(KB_FIXTURE_FILE);
    const row = page.getByRole("row").filter({ hasText: KB_FIXTURE_NAME });
    await expect(row.getByText("indexed", { exact: true })).toBeVisible({
      timeout: INDEXING_TIMEOUT_MS,
    });
  });

  await test.step("create a dataset with one case", async () => {
    await openSection(page, "Evaluation");
    await page.getByRole("button", { name: "New dataset" }).first().click();
    const datasetDialog = page.getByRole("dialog", { name: "New dataset" });
    await datasetDialog.getByLabel("Name").fill(`Handbook QA ${suffix}`);
    await datasetDialog.getByRole("button", { name: "Create" }).click();

    await page.getByRole("button", { name: "Add case" }).first().click();
    const caseDialog = page.getByRole("dialog", { name: "Add case" });
    await caseDialog.getByLabel("Question").fill(PLAYGROUND_QUESTION);
    await caseDialog.getByLabel("Expected answer").fill("Ember");
    await caseDialog.getByLabel("Expected sources").fill(KB_FIXTURE_NAME);
    await caseDialog.getByRole("button", { name: "Add case" }).click();
    await expect(page.getByRole("table", { name: "Cases" })).toContainText(PLAYGROUND_QUESTION);
  });

  await test.step("evaluate the Hybrid search preset and read the report", async () => {
    await page.getByRole("button", { name: "Run evaluation" }).click();
    const runDialog = page.getByRole("dialog", { name: "Run evaluation" });
    await runDialog.getByText("Code pipeline").click();
    await runDialog
      .getByRole("combobox", { name: "Pipeline" })
      .selectOption({ label: "Hybrid search + RRF" });
    await runDialog.getByRole("button", { name: "Start evaluation" }).click();

    const report = page.getByRole("region", { name: "Run report" });
    await expect(report.getByText("succeeded", { exact: true }).first()).toBeVisible({
      timeout: RUN_TIMEOUT_MS,
    });
    const metrics = report.getByRole("list", { name: "Metrics" });
    await expect(metrics).toContainText("Hit rate@k");
    await expect(metrics).toContainText("Contains answer");
  });

  await test.step("open the monitoring dashboard and switch windows", async () => {
    // Pipeline-target evaluations do not create runs, so this new project has none yet.
    await openSection(page, "Monitoring");
    await expect(page.getByText("No runs in this window")).toBeVisible();
    await page.getByRole("combobox", { name: "Time window" }).selectOption("7d");
    await page.getByRole("combobox", { name: "Filter by source" }).selectOption("evaluation");
    await expect(page.getByText("No runs in this window")).toBeVisible();
  });
});
