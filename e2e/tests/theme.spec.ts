/**
 * Theme toggle (v0.2): switching to dark sets `data-theme="dark"` on <html>, and the choice
 * survives a reload (persisted in localStorage and applied before first paint).
 *
 * The toggle is a labelled group of toggle buttons (see ThemeToggle in the frontend), and it is
 * rendered on the auth pages too, so this test does not need an account.
 */
import { expect, test } from "@playwright/test";

const THEME_GROUP_NAME = "Color theme";
const DARK_BUTTON_NAME = "Dark theme";

test.describe("theme", () => {
  test("switching to dark persists across reload", async ({ page }) => {
    await page.goto("/register");

    const themeGroup = page.getByRole("group", { name: THEME_GROUP_NAME });
    const darkButton = themeGroup.getByRole("button", { name: DARK_BUTTON_NAME });

    await test.step("select the dark theme", async () => {
      await darkButton.click();
      await expect(darkButton).toHaveAttribute("aria-pressed", "true");
      await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    });

    await test.step("the dark theme survives a reload", async () => {
      await page.reload();
      await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
      await expect(
        page.getByRole("group", { name: THEME_GROUP_NAME }).getByRole("button", {
          name: DARK_BUTTON_NAME,
        }),
      ).toHaveAttribute("aria-pressed", "true");
    });
  });
});
