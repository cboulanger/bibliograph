import { expect, test } from "@playwright/test";
import { choose, login, widget } from "../../../../tests/e2e/helpers.js";

const USER = "application/toolbar/user";
const LIBRARIES = "application/toolbar/references-library";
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
  await login(page, "bob");
  await expect(widget(page, LIBRARIES)).toContainText("Libraries");
  await choose(page, USER, "preferences");
  await expect(widget(page, LANGUAGE)).toBeVisible();
  await chooseLanguage(page, "de");
  await expect(widget(page, LIBRARIES)).toContainText("Bibliotheken");
  await page.reload();
  await expect(widget(page, LIBRARIES)).toContainText("Bibliotheken");
  await choose(page, USER, "preferences");
  await chooseLanguage(page, "auto");
  await expect(widget(page, LIBRARIES)).toContainText("Libraries");
});
