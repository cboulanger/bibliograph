import { expect, test } from "@playwright/test";
import { choose, LIST, login, widget } from "../../../../tests/e2e/helpers.js";

const USER = "application/toolbar/user";
const LANGUAGE = `${USER}/preferences/window/tabs/preferences.language`;

/**
 * @param {import("@playwright/test").Page} page
 * @param {string} language
 * @returns {Promise<void>}
 */
async function chooseLanguage(page, language) {
  await page.evaluate(([id, value]) => window.qx.core.Id.getQxObject(id).setModelSelection([value]), [LANGUAGE, language]);
}

test("the language is a setting of the user", async ({ page }) => {
  const table = widget(page, `${LIST}/table`);
  await login(page, "bob");
  await expect(table).toContainText("Title");
  await choose(page, USER, "preferences");
  await expect(widget(page, LANGUAGE)).toBeVisible();
  await chooseLanguage(page, "de");
  await expect(table).toContainText("Titel");
  await page.reload();
  await expect(table).toContainText("Titel");
  await choose(page, USER, "preferences");
  await chooseLanguage(page, "auto");
  await expect(table).toContainText("Title");
});
