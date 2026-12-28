import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, widget } from "../../../../tests/e2e/helpers.js";

const URL = "/api/v1/plugins/references/libraries/books";
const ATTACHMENTS = `${EDITOR}/attachments`;
const OCR = `${ATTACHMENTS}/toolbar/ocr`;
const MESSAGE = "application/dialog/message";
const TEXT = "The society of the present is a society of organizations, and its law follows from this. Nobody has planned it, but everybody lives in it.";

/**
 * Creates an item, and selects it
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} key
 * @returns {Promise<void>}
 */
async function openItem(page, key) {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ key, type: "book", fields: { title: `Scanned ${key}`, language: "de-CH" } }]);
  await page.evaluate(async item => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.select, [item]);
  }, key);
}

/**
 * @param {import("@playwright/test").TestInfo} info
 * @returns {string} path of a PDF with an image of a text
 */
function scan(info) {
  const path = info.outputPath("scan.pdf");
  execFileSync("uv", ["run", "python", "plugins/ocr/tests/e2e/scan.py", path, TEXT]);
  return path;
}

test("recognize the text of an attachment", async ({ page }, info) => {
  await openItem(page, "OCRONE");
  await widget(page, `${EDITOR}/toolbar/attachments`).click();
  await expect(widget(page, OCR)).toBeHidden();
  const chooser = page.waitForEvent("filechooser");
  await widget(page, `${ATTACHMENTS}/toolbar/add`).click();
  await (await chooser).setFiles(scan(info));
  await expect(widget(page, `${ATTACHMENTS}/list/item-0`)).toContainText("scan.pdf");

  await widget(page, `${OCR}/button`).click();
  const languages = widget(page, `${OCR}/dialog/languages`);
  await expect(languages.getByText("English")).toBeVisible();
  const start = widget(page, `${OCR}/dialog/start`);
  await languages.getByText("English").click();
  await widget(page, `${OCR}/dialog/keepOld`).click();
  await start.click();
  await expect(widget(page, `${OCR}/cancel`)).toBeVisible();
  await expect(widget(page, MESSAGE)).toContainText("The text of “scan.pdf” was recognized.", { timeout: 60_000 });
  await page.keyboard.press("Enter");
  await expect(widget(page, OCR)).toBeVisible();
  await expect(widget(page, `${ATTACHMENTS}/list/item-1`)).toContainText("scan");

  // Now there is a text
  const names = await widget(page, `${ATTACHMENTS}/list`).allInnerTexts();
  expect(names.join()).toContain("scan (original).pdf");
  await widget(page, `${ATTACHMENTS}/list`).getByText("scan.pdf", { exact: true }).click();
  await widget(page, `${OCR}/button`).click();
  await start.click();
  await expect(widget(page, MESSAGE)).toContainText("has a text already", { timeout: 60_000 });
});

test("recognize the text before references are extracted", async ({ page }, info) => {
  await openItem(page, "OCRTWO");
  await widget(page, `${EDITOR}/toolbar/citation_links-citing`).click();
  const button = `${EDITOR}/citation_links-citing/reference_extraction/button`;
  const chooser = page.waitForEvent("filechooser");
  await widget(page, button).click();
  await widget(page, `${button}/simulated_extractor`).click();
  await (await chooser).setFiles(scan(info));
  await expect(widget(page, `${OCR}/dialog/reason`)).toContainText("images instead of text");
  await widget(page, `${OCR}/dialog/start`).click();
  await expect(widget(page, MESSAGE)).toContainText("Extract the references now?", { timeout: 60_000 });
  await page.keyboard.press("Enter");
  await expect(widget(page, MESSAGE)).toContainText("No references were found");
});

test.afterEach(async ({ page }) => {
  const found = await (await page.request.get(`${URL}/items?limit=200`)).json();
  const wanted = found.items.filter(({ key }) => key.startsWith("OCR"));
  await page.request.post(`${URL}/deleted-items`, {
    data: Object.fromEntries(wanted.map(({ key, version }) => [key, version]))
  });
});
