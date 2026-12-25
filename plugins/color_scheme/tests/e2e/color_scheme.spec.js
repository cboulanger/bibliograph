import { expect, test } from "@playwright/test";
import { login, widget } from "../../../../tests/e2e/helpers.js";

const BUTTON = "application/toolbar/preferences";
const SETTING = `${BUTTON}/window/tabs/color_scheme.choice`;

/**
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<string>} "light" or "dark"
 */
function active(page) {
  return page.evaluate(() => window.qxl.bootlace.ColorScheme.getInstance().getActive());
}

/**
 * @param {import("@playwright/test").Page} page
 * @param {string} choice
 * @returns {Promise<void>}
 */
async function choose(page, choice) {
  await page.evaluate(([id, value]) => window.qx.core.Id.getQxObject(id).setModelSelection([value]), [SETTING, choice]);
}

test("light or dark is a setting of the user", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await login(page, "carl");
  await widget(page, BUTTON).click();
  await expect(widget(page, SETTING)).toBeVisible();
  await choose(page, "dark");
  await expect.poll(() => active(page)).toBe("dark");

  await page.reload();
  await expect(widget(page, "application/window")).toBeVisible();
  expect(await active(page)).toBe("dark");

  // The next user starts with the setting of the system
  await widget(page, "application/logout").click();
  await expect(widget(page, "application/login")).toBeVisible();
  await expect.poll(() => active(page)).toBe("light");

  // The choice belongs to the account, not only to the browser
  await login(page, "carl");
  await expect.poll(() => active(page)).toBe("dark");
  await widget(page, BUTTON).click();
  await choose(page, "system");
  await expect.poll(() => active(page)).toBe("light");
});
