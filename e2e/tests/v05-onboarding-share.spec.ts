/**
 * v0.5: first run with the sample project, then share its deployment as a public chat:
 * enable the link, chat logged-out with a follow-up (server-side memory), see the transcript,
 * and rotate the link so the old one stops working.
 *
 * Uses accessible roles/labels only (see docs/testing.md, "E2E selector contract").
 * The widget-on-another-origin flow lives in v05-embed.spec.ts.
 */
import { expect, test, type Page } from "@playwright/test";

import { RUN_TIMEOUT_MS, TEST_PASSWORD, uniqueSuffix } from "../support/constants";

const suffix = uniqueSuffix();

async function openSection(page: Page, section: string): Promise<void> {
  await page.getByRole("navigation").getByRole("link", { name: section }).click();
  await expect(page.getByRole("heading", { name: section, level: 1 })).toBeVisible();
}

test("sample project, public chat with memory, transcript and link rotation", async ({
  page,
  browser,
}) => {
  await test.step("register and explore the sample project", async () => {
    await page.goto("/register");
    await page.getByLabel("Name", { exact: true }).fill(`e2e v05 ${suffix}`);
    await page.getByLabel("Email").fill(`e2e-v05-${suffix}@example.com`);
    await page.getByLabel("Password", { exact: true }).fill(TEST_PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { name: "Projects", level: 1 })).toBeVisible();

    await page.getByRole("button", { name: "Explore a sample project" }).first().click();
    await expect(page.getByRole("heading", { name: "Getting started" })).toBeVisible({
      timeout: RUN_TIMEOUT_MS,
    });
    await expect(page.getByRole("progressbar", { name: "Getting started progress" })).toBeVisible();
  });

  await test.step("the playground says which model answers", async () => {
    await openSection(page, "Playground");
    await expect(page.getByText(/Local demo model|Answers use/)).toBeVisible();
  });

  let shareLink = "";
  await test.step("enable public chat on the sample deployment", async () => {
    await openSection(page, "Deployments");
    await page.getByText("Share & embed").first().click();
    await expect(page.getByText(/not locked to your domain/)).toBeVisible();
    await page.getByRole("button", { name: "Enable public chat" }).click();
    await expect(page.getByRole("button", { name: "Disable public chat" })).toBeVisible();
    const link = page.getByLabel(/^Share link for /);
    await expect(link).toContainText("/c/");
    shareLink = ((await link.textContent()) ?? "").trim();
    await expect(page.getByLabel(/^Widget snippet for /)).toContainText("widget.js");
  });

  await test.step("chat logged-out with a follow-up question", async () => {
    const visitor = await browser.newContext();
    const chat = await visitor.newPage();
    await chat.goto(shareLink);
    const composer = chat.getByRole("textbox", { name: "Message" });
    await expect(composer).toBeEnabled({ timeout: RUN_TIMEOUT_MS });
    await composer.fill("What is RAGForge?");
    await chat.getByRole("button", { name: "Send" }).click();
    const answers = chat.getByRole("article", { name: "Assistant answer" });
    await expect(answers.first()).toBeVisible({ timeout: RUN_TIMEOUT_MS });

    await composer.fill("Does it support MCP?");
    await chat.getByRole("button", { name: "Send" }).click();
    await expect(answers).toHaveCount(2, { timeout: RUN_TIMEOUT_MS });
    await visitor.close();
  });

  await test.step("the owner sees the transcript", async () => {
    await page.reload();
    await page.getByText("Conversations").first().click();
    await page.getByRole("button", { name: /^What is RAGForge\?/ }).click();
    await expect(page.getByRole("list", { name: "Transcript" })).toContainText(
      "Does it support MCP?",
    );
  });

  await test.step("rotating the link turns the old one off", async () => {
    await page.getByText("Share & embed").first().click();
    await page.getByRole("button", { name: "Rotate link" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Rotate link" }).click();
    await expect(page.getByLabel(/^Share link for /)).not.toHaveText(shareLink);

    const visitor = await browser.newContext();
    const chat = await visitor.newPage();
    await chat.goto(shareLink);
    await expect(chat.getByRole("heading", { name: "This chat isn't available" })).toBeVisible({
      timeout: RUN_TIMEOUT_MS,
    });
    await visitor.close();
  });
});
