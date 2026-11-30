/**
 * v0.3 Pipeline Studio: register → project → knowledge base → indexed → pick the Corrective RAG
 * preset → run it live (LangGraph stages light up) → answer + citations → save → deploy as a flow.
 *
 * Uses accessible roles/labels only (see docs/testing.md, "E2E selector contract").
 */
import { expect, test } from "@playwright/test";

import {
  EXPECTED_ANSWER_FACT,
  INDEXING_TIMEOUT_MS,
  KB_FIXTURE_FILE,
  KB_FIXTURE_NAME,
  PLAYGROUND_QUESTION,
  RUN_TIMEOUT_MS,
  TEST_PASSWORD,
  uniqueSuffix,
} from "../support/constants";

const suffix = uniqueSuffix();
const PRESET = "Corrective RAG (CRAG)";

test("pipeline studio: run a LangGraph preset, save it and deploy it", async ({ page }) => {
  await test.step("register, create a project and an indexed knowledge base", async () => {
    await page.goto("/register");
    await page.getByLabel("Name", { exact: true }).fill(`e2e pipelines ${suffix}`);
    await page.getByLabel("Email").fill(`e2e-pipelines-${suffix}@example.com`);
    await page.getByLabel("Password", { exact: true }).fill(TEST_PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { name: "Projects", level: 1 })).toBeVisible();

    await page.getByRole("button", { name: "New project" }).first().click();
    const projectDialog = page.getByRole("dialog", { name: "New project" });
    await projectDialog.getByLabel("Name").fill(`Pipelines ${suffix}`);
    await projectDialog.getByRole("button", { name: "Create" }).click();

    await page.getByRole("navigation").getByRole("link", { name: "Knowledge bases" }).click();
    await page.getByRole("button", { name: "New knowledge base" }).first().click();
    const kbDialog = page.getByRole("dialog", { name: "New knowledge base" });
    await kbDialog.getByLabel("Name").fill(`Pipelines KB ${suffix}`);
    await kbDialog.getByRole("button", { name: "Create" }).click();
    await page.getByLabel("Upload document").setInputFiles(KB_FIXTURE_FILE);
    const row = page.getByRole("row").filter({ hasText: KB_FIXTURE_NAME });
    await expect(row.getByText("indexed", { exact: true })).toBeVisible({
      timeout: INDEXING_TIMEOUT_MS,
    });
  });

  await test.step("open Pipeline Studio and run the Corrective RAG preset", async () => {
    await page.getByRole("navigation").getByRole("link", { name: "Pipelines" }).click();
    await expect(page.getByRole("heading", { name: "Pipeline Studio", level: 1 })).toBeVisible();
    await page
      .getByRole("button", {
        name: new RegExp(`^${PRESET.replace(/[()]/g, "\\$&")}`),
      })
      .click();
    // The compiled LangGraph topology is drawn, including the corrective rewrite loop.
    const stages = page.getByRole("group", { name: "Pipeline stages" });
    for (const stage of ["Keyword search", "Grade documents", "Rewrite query"]) {
      await expect(stages.getByRole("button", { name: stage })).toBeVisible();
    }

    await page.getByLabel("Question", { exact: true }).fill(PLAYGROUND_QUESTION);
    await page.getByRole("button", { name: "Run", exact: true }).click();
    await expect(page.getByText("Pipeline finished.")).toBeVisible({
      timeout: RUN_TIMEOUT_MS,
    });
    await expect(page.getByText(EXPECTED_ANSWER_FACT).first()).toBeVisible();
    await expect(page.getByText(KB_FIXTURE_NAME).first()).toBeVisible();
  });

  await test.step("save the pipeline and deploy it as a flow", async () => {
    await page.getByRole("button", { name: "Save", exact: true }).click();
    const saveDialog = page.getByRole("dialog", { name: "Save new pipeline" });
    await saveDialog.getByRole("button", { name: "Save", exact: true }).click();
    await expect(saveDialog).toBeHidden();
    await expect(page.getByRole("region", { name: "Saved pipelines" })).toContainText(PRESET);

    await page.getByRole("button", { name: "Deploy", exact: true }).click();
    const deployDialog = page.getByRole("dialog", { name: "Deploy pipeline" });
    await deployDialog.getByRole("button", { name: "Deploy", exact: true }).click();
    await expect(deployDialog.getByText(/Deployed/)).toBeVisible({
      timeout: RUN_TIMEOUT_MS,
    });
  });
});
