/**
 * Playwright configuration for the RAGForge critical-path suite.
 *
 * The suite runs against an already-running stack (API :8000, worker, Vite :5173), started
 * with `make dev` locally or by the CI e2e job. Override the target with E2E_BASE_URL.
 * v05-embed.spec.ts also talks to the API directly (E2E_API_URL, default http://127.0.0.1:8000) and
 * serves its "customer site" from a fake cross-origin host via page.route, so no second server is needed.
 */
import { defineConfig, devices } from "@playwright/test";

const BASE_URL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:5173";
const IS_CI = Boolean(process.env.CI);
const TEST_TIMEOUT_MS = 180_000;
const EXPECT_TIMEOUT_MS = 10_000;
const CI_RETRIES = 1;

export default defineConfig({
  testDir: "./tests",
  timeout: TEST_TIMEOUT_MS,
  expect: { timeout: EXPECT_TIMEOUT_MS },
  fullyParallel: false,
  workers: 1,
  forbidOnly: IS_CI,
  retries: IS_CI ? CI_RETRIES : 0,
  reporter: IS_CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
