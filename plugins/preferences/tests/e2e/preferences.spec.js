import { expect, test } from "@playwright/test";
import { login, widget } from "../../../../tests/e2e/helpers.js";

const BUTTON = "application/toolbar/preferences";
const LANGUAGE = `${BUTTON}/window/tabs/preferences.language`;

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
  await expect(widget(page, BUTTON)).toContainText("Settings");
  await widget(page, BUTTON).click();
  await expect(widget(page, LANGUAGE)).toBeVisible();
  await chooseLanguage(page, "de");
  await expect(widget(page, BUTTON)).toContainText("Einstellungen");
  await page.reload();
  await expect(widget(page, BUTTON)).toContainText("Einstellungen");
  await widget(page, BUTTON).click();
  await chooseLanguage(page, "auto");
  await expect(widget(page, BUTTON)).toContainText("Settings");
});
