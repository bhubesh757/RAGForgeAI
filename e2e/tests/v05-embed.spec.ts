/**
 * v0.5 embed path: a third-party page (a different origin from the app) loads widget.js, the chat
 * bubble opens the hosted chat in an iframe, an answer appears, and the owner's daily cap turns
 * into a friendly limit once exhausted. Also checks the kill switch and rotation (uniform 404).
 *
 * The "customer site" is a fake origin served by Playwright (`page.route`), so no second web
 * server is needed while the page is still genuinely cross-origin with respect to the app.
 */
import { expect, test, type APIRequestContext } from "@playwright/test";

import { TEST_PASSWORD, uniqueSuffix } from "../support/constants";

const API_URL = process.env.E2E_API_URL ?? "http://127.0.0.1:8000";
const API = `${API_URL}/api/v1`;
const APP_URL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:5173";
const HOST_ORIGIN = "http://127.0.0.1:5199";
const QUESTION = "What is a code pipeline?";

interface Setup {
  headers: Record<string, string>;
  shareUrl: string;
  publicId: string;
}

async function createSharedSample(request: APIRequestContext): Promise<Setup> {
  const email = `e2e-embed-${uniqueSuffix()}@example.com`;
  const register = await request.post(`${API}/auth/register`, {
    data: { email, password: TEST_PASSWORD, display_name: "embed e2e" },
  });
  expect(register.status()).toBe(201);
  const headers = {
    Authorization: `Bearer ${(await register.json()).access_token}`,
  };

  const sample = await request.post(`${API}/projects/sample`, { headers });
  expect([200, 201]).toContain(sample.status());
  const projectId = (await sample.json()).id as string;

  const deployments = await request.get(`${API}/projects/${projectId}/deployments`, { headers });
  const deploymentId = (await deployments.json()).items[0].id as string;
  const shareUrl = `${API}/projects/${projectId}/deployments/${deploymentId}/share`;
  const put = await request.put(shareUrl, { headers, data: { enabled: true } });
  expect(put.status()).toBe(200);
  return {
    headers,
    shareUrl,
    publicId: (await put.json()).public_id as string,
  };
}

// The fake customer page is fulfilled by page.route, so Chrome treats it as a public origin and its
// Local Network Access checks block it from loading widget.js on localhost. In production both the
// customer site and GitHub Pages are public origins, so this only relaxes the test environment.
test.use({
  launchOptions: {
    args: [
      "--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights",
    ],
  },
});

test.describe.serial("embeddable chat widget", () => {
  let setup: Setup;

  test.beforeAll(async ({ playwright }) => {
    const request = await playwright.request.newContext();
    setup = await createSharedSample(request);
    await request.dispose();
  });

  test("a customer site can embed the widget and get an answer", async ({ page }) => {
    const hostPage = `<!doctype html><html lang="en"><body><h1>Customer site</h1>
      <script src="${APP_URL}/widget.js" data-chat="${setup.publicId}" async></script></body></html>`;
    await page.route(`${HOST_ORIGIN}/**`, (route) =>
      route.fulfill({ status: 200, contentType: "text/html", body: hostPage }),
    );
    await page.goto(`${HOST_ORIGIN}/index.html`);
    expect(new URL(page.url()).origin).not.toBe(new URL(APP_URL).origin);

    await page.getByRole("button", { name: /open chat/i }).click();
    const chat = page.frameLocator("iframe");
    await chat.getByRole("textbox").fill(QUESTION);
    await chat.getByRole("button", { name: /send/i }).click();
    await expect(chat.getByText(QUESTION)).toBeVisible();
    // An assistant reply (answer or an honest failure message) must appear; never a blank bubble.
    await expect(
      chat.getByRole("article").or(chat.getByTestId("assistant-message")).first(),
    ).toBeVisible({
      timeout: 90_000,
    });
  });

  test("the daily cap yields a clear 429 and stops further messages", async ({ request }) => {
    // Earlier tests in this file already used some of today's messages: allow exactly one more.
    const current = await request.get(setup.shareUrl, { headers: setup.headers });
    const used: number = (await current.json()).usage_today.messages;
    const capped = await request.put(setup.shareUrl, {
      headers: setup.headers,
      data: { daily_message_cap: used + 1, rate_limit_per_min: 60 },
    });
    expect(capped.status()).toBe(200);
    const url = `${API}/public/chat/${setup.publicId}/messages`;
    const first = await request.post(url, { data: { message: QUESTION } });
    expect(first.status()).toBe(200);
    const second = await request.post(url, { data: { message: QUESTION } });
    expect(second.status()).toBe(429);
    expect((await second.json()).error.code).toBe("daily_cap_reached");
  });

  test("kill switch and rotation make the old link a uniform 404", async ({ request }) => {
    const off = await request.put(setup.shareUrl, {
      headers: setup.headers,
      data: { enabled: false },
    });
    expect(off.status()).toBe(200);
    const disabled = await request.get(`${API}/public/chat/${setup.publicId}`);
    const unknown = await request.get(`${API}/public/chat/${"z".repeat(22)}`);
    expect(disabled.status()).toBe(404);
    expect(unknown.status()).toBe(404);
    const strip = (body: { error: Record<string, unknown> }) => ({
      ...body.error,
      request_id: 0,
    });
    expect(strip(await disabled.json())).toEqual(strip(await unknown.json()));

    await request.put(setup.shareUrl, {
      headers: setup.headers,
      data: { enabled: true },
    });
    const rotated = await request.post(`${setup.shareUrl}/rotate`, {
      headers: setup.headers,
    });
    expect(rotated.status()).toBe(200);
    expect((await request.get(`${API}/public/chat/${setup.publicId}`)).status()).toBe(404);
    const fresh = (await rotated.json()).public_id as string;
    expect((await request.get(`${API}/public/chat/${fresh}`)).status()).toBe(200);
  });
});
