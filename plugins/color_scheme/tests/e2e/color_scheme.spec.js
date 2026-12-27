import { expect, test } from "@playwright/test";
import { choose, login, logout, widget } from "../../../../tests/e2e/helpers.js";

const USER = "application/toolbar/user";
const SETTING = `${USER}/preferences/window/tabs/color_scheme.choice`;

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
async function chooseColors(page, choice) {
  await page.evaluate(([id, value]) => window.qx.core.Id.getQxObject(id).setModelSelection([value]), [SETTING, choice]);
}

test("light or dark is a setting of the user", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await login(page, "carl");
  await choose(page, USER, "preferences");
  await expect(widget(page, SETTING)).toBeVisible();
  await chooseColors(page, "dark");
  await expect.poll(() => active(page)).toBe("dark");

  await page.reload();
  await expect(widget(page, "application/window")).toBeVisible();
  expect(await active(page)).toBe("dark");

  // The next user starts with the setting of the system
  await logout(page);
  await expect(widget(page, "application/login")).toBeVisible();
  await expect.poll(() => active(page)).toBe("light");

  // The choice belongs to the account, not only to the browser
  await login(page, "carl");
  await expect.poll(() => active(page)).toBe("dark");
  await choose(page, USER, "preferences");
  await chooseColors(page, "system");
  await expect.poll(() => active(page)).toBe("light");
});

test("a default of the administrators reaches users who have chosen nothing", async ({ page, browser }) => {
  // Light, because the other tests run at the same time, and use light colors anyway
  const field = "application/toolbar/admin/preferences-defaults/window/fields";
  const context = await browser.newContext({ colorScheme: "dark" });
  const other = await context.newPage();
  await login(other, "ann");
  await expect.poll(() => active(other)).toBe("dark");

  await login(page, "admin");
  await choose(page, "application/toolbar/admin", "preferences-defaults");
  const reset = widget(page, `${field}/reset-color_scheme.choice`);
  await expect(widget(page, `${field}/color_scheme.choice`)).toBeVisible();
  await expect(reset).toBeHidden();
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).setModelSelection(["light"]), `${field}/color_scheme.choice`);
  await expect.poll(() => active(other)).toBe("light");
  await choose(other, USER, "preferences");
  await expect(widget(other, SETTING)).toContainText("Light");
  await expect(widget(other, `${USER}/preferences/window/tabs/reset-color_scheme.choice`)).toBeHidden();

  await reset.click();
  await expect.poll(() => active(other)).toBe("dark");
  await context.close();
});
