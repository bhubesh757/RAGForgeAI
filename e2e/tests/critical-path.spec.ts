/**
 * Critical path from build.md §9 (E2E): register → project → knowledge base → upload → indexed →
 * playground question → answer + citations → run inspector → visual flow (import, validate, run,
 * trace) → reload and confirm persistence.
 *
 * Uses only accessible roles/labels (see docs/testing.md, "E2E selector contract"), except
 * `.react-flow__node`, which is React Flow's stable node class.
 */
import { expect, test, type Page } from "@playwright/test";

import {
  EXPECTED_ANSWER_FACT,
  FLOW_FIXTURE_FILE,
  FLOW_FIXTURE_NODE_COUNT,
  FLOW_RUN_EXPECTED_OUTPUT,
  FLOW_RUN_INPUT,
  INDEXING_TIMEOUT_MS,
  KB_FIXTURE_FILE,
  KB_FIXTURE_NAME,
  PLAYGROUND_QUESTION,
  RUN_TIMEOUT_MS,
  TEST_PASSWORD,
  uniqueSuffix,
} from "../support/constants";

const suffix = uniqueSuffix();
const email = `e2e-${suffix}@example.com`;
const projectName = `E2E Project ${suffix}`;
const kbName = `E2E KB ${suffix}`;
const flowName = `E2E Flow ${suffix}`;

async function openProjectSection(page: Page, section: string): Promise<void> {
  await page.getByRole("navigation").getByRole("link", { name: section }).click();
  await expect(page.getByRole("heading", { name: section, level: 1 })).toBeVisible();
}

test.describe.serial("critical path", () => {
  test("register, build a knowledge base, ask, inspect, build a flow, persist", async ({
    page,
  }) => {
    await test.step("register a new account", async () => {
      await page.goto("/register");
      await page.getByLabel("Name", { exact: true }).fill(`e2e ${suffix}`);
      await page.getByLabel("Email").fill(email);
      await page.getByLabel("Password", { exact: true }).fill(TEST_PASSWORD);
      await page.getByRole("button", { name: "Create account" }).click();
      await expect(page.getByRole("heading", { name: "Projects", level: 1 })).toBeVisible();
    });

    await test.step("create a project", async () => {
      await page.getByRole("button", { name: "New project" }).first().click();
      const dialog = page.getByRole("dialog", { name: "New project" });
      await dialog.getByLabel("Name").fill(projectName);
      await dialog.getByRole("button", { name: "Create" }).click();
      await expect(page.getByRole("heading", { name: projectName })).toBeVisible();
    });

    await test.step("create a knowledge base", async () => {
      await openProjectSection(page, "Knowledge bases");
      await page.getByRole("button", { name: "New knowledge base" }).first().click();
      const dialog = page.getByRole("dialog", { name: "New knowledge base" });
      await dialog.getByLabel("Name").fill(kbName);
      await dialog.getByRole("button", { name: "Create" }).click();
      // Creating a knowledge base navigates straight to its detail page.
      await expect(page.getByRole("heading", { name: kbName })).toBeVisible();
    });

    await test.step("upload a TXT document and wait until it is indexed", async () => {
      await page.getByLabel("Upload document").setInputFiles(KB_FIXTURE_FILE);
      const row = page.getByRole("row").filter({ hasText: KB_FIXTURE_NAME });
      await expect(row).toBeVisible();
      await expect(row.getByText("indexed", { exact: true })).toBeVisible({
        timeout: INDEXING_TIMEOUT_MS,
      });
    });

    await test.step("ask a question in the playground and see answer + citations", async () => {
      await openProjectSection(page, "Playground");
      const kbSelect = page.getByRole("combobox", { name: "Knowledge base" });
      const kbValue = await kbSelect.locator("option", { hasText: kbName }).getAttribute("value");
      expect(kbValue).toBeTruthy();
      await kbSelect.selectOption(kbValue as string);
      await page.getByLabel("Question", { exact: true }).fill(PLAYGROUND_QUESTION);
      await page.getByRole("button", { name: "Ask" }).click();

      const answer = page.getByRole("article", { name: "Assistant answer" }).last();
      await expect(answer).toContainText(EXPECTED_ANSWER_FACT, {
        timeout: RUN_TIMEOUT_MS,
      });
      const sources = answer.getByRole("region", { name: "Sources" });
      await expect(sources).toContainText(KB_FIXTURE_NAME);
    });

    await test.step("open the run inspector for the answer", async () => {
      await page
        .getByRole("article", { name: "Assistant answer" })
        .last()
        .getByRole("button", { name: "Inspect" })
        .click();
      await page.getByRole("tab", { name: "Trace" }).click();
      await page.getByRole("link", { name: "Open full run page" }).click();
      await expect(page.getByRole("heading", { name: "Run", level: 1 })).toBeVisible();
      await expect(page.getByText("succeeded", { exact: true }).first()).toBeVisible();
      await expect(page.getByRole("listitem").filter({ hasText: "rag.retriever" })).toBeVisible();
    });

    await test.step("create a visual flow from an exported graph and validate it", async () => {
      await openProjectSection(page, "Flows");
      await page.getByRole("button", { name: "New flow" }).first().click();
      const dialog = page.getByRole("dialog", { name: "New flow" });
      await dialog.getByLabel("Name").fill(flowName);
      await dialog.getByRole("button", { name: "Create" }).click();
      await expect(page.getByRole("heading", { name: flowName })).toBeVisible();

      await page.getByLabel("Import flow").setInputFiles(FLOW_FIXTURE_FILE);
      await expect(page.locator(".react-flow__node")).toHaveCount(FLOW_FIXTURE_NODE_COUNT);
      await page.getByRole("button", { name: "Save" }).click();
      await expect(page.getByRole("status")).toContainText("Saved");

      await page.getByRole("button", { name: "Validate" }).click();
      await expect(page.getByRole("status")).toContainText("Flow is valid");
    });

    await test.step("run the flow and inspect its trace", async () => {
      await page.getByRole("button", { name: "Run" }).click();
      const dialog = page.getByRole("dialog", { name: "Run flow" });
      await dialog.getByLabel("question").fill(FLOW_RUN_INPUT);
      await dialog.getByRole("button", { name: "Start run" }).click();

      const trace = page.getByRole("region", { name: "Run trace" });
      await expect(trace.getByText("succeeded", { exact: true }).first()).toBeVisible({
        timeout: RUN_TIMEOUT_MS,
      });
      await expect(trace).toContainText(FLOW_RUN_EXPECTED_OUTPUT);
      for (const nodeType of ["core.input", "core.text_transform", "core.output"]) {
        await expect(trace.getByRole("listitem").filter({ hasText: nodeType })).toBeVisible();
      }
    });

    await test.step("reload and confirm everything persisted", async () => {
      await page.reload();
      await expect(page.getByRole("heading", { name: flowName })).toBeVisible();
      await expect(page.locator(".react-flow__node")).toHaveCount(FLOW_FIXTURE_NODE_COUNT);

      await openProjectSection(page, "Knowledge bases");
      await page.getByRole("link", { name: kbName }).click();
      await expect(
        page.getByRole("row").filter({ hasText: KB_FIXTURE_NAME }).getByText("indexed", {
          exact: true,
        }),
      ).toBeVisible();

      // The playground heading shows the restored session's title here, not "Playground".
      await page.getByRole("navigation").getByRole("link", { name: "Playground" }).click();
      await expect(page.getByRole("article", { name: "Assistant answer" }).last()).toContainText(
        EXPECTED_ANSWER_FACT,
      );
    });
  });
});
