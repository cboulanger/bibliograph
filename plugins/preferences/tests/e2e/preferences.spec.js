import { expect, test } from "@playwright/test";
import { choose, login, widget } from "../../../../tests/e2e/helpers.js";

const SETUP = "application/toolbar/setup";
const LANGUAGE = `${SETUP}/preferences/window/tabs/preferences.language`;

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
  await expect(widget(page, SETUP)).toContainText("Setup");
  await choose(page, SETUP, "preferences");
  await expect(widget(page, LANGUAGE)).toBeVisible();
  await chooseLanguage(page, "de");
  await expect(widget(page, SETUP)).toContainText("Einrichtung");
  await page.reload();
  await expect(widget(page, SETUP)).toContainText("Einrichtung");
  await choose(page, SETUP, "preferences");
  await chooseLanguage(page, "auto");
  await expect(widget(page, SETUP)).toContainText("Setup");
});
