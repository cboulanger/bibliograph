import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { addItems, choose, EDITOR, login, openLibrary, openTab, widget } from "../../../../tests/e2e/helpers.js";

const ADMIN = "application/toolbar/admin";
const PLUGINS = `${ADMIN}/access_admin-plugins/window/plugins`;
const FORM = `${PLUGINS}/details/settings/form`;
const FLAVORS = `${FORM}/setting-flavors`;
const CITING = `${EDITOR}/citation_links-citing`;
const BUTTON = `${CITING}/reference_extraction/button`;
const ITEMS = "/api/v1/plugins/references/libraries/books";
const TEXT = "This article has a text layer, and the text is long enough, so that nobody takes the document for a scanned one.";

// The answers of the server are in `../web.json`
test("connect a server, choose its flavors and extract references", async ({ page, browser }, info) => {
  const context = await browser.newContext();
  const ann = await context.newPage();
  await login(ann, "ann");
  await openLibrary(ann, "books");
  await addItems(ann, "books", [{ key: "XGROBID", type: "book", fields: { title: "Sociology of law" } }]);
  await ann.evaluate(async () => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.select, ["XGROBID"]);
  });
  await widget(ann, `${EDITOR}/toolbar/citation_links-citing`).click();

  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-plugins");
  await widget(page, `${PLUGINS}/search`).fill("GROBID");
  await widget(page, `${PLUGINS}/list`).getByText("GROBID", { exact: true }).click();
  await openTab(page, `${PLUGINS}/details/tabs/settings`);
  await expect(widget(page, `${FLAVORS}/enabled-standard`)).toBeVisible();
  await expect(widget(page, `${FLAVORS}/enabled-sdo-ietf`)).toHaveCount(0);
  await widget(page, `${FORM}/setting-address`).fill("http://grobid.test:8070");
  await widget(page, `${FORM}/check`).click();
  await expect(widget(page, "application/dialog/message")).toContainText("0.8.2");
  await page.keyboard.press("Enter");
  // The form shows the flavors without being opened again
  await widget(page, `${FLAVORS}/enabled-sdo-ietf`).click();
  // SHOT1

  // The menu of a user who is logged in already changes too
  await widget(ann, BUTTON).click();
  await expect(widget(ann, `${BUTTON}/grobid-sdo-ietf`)).toBeVisible();
  await expect(widget(ann, `${BUTTON}/grobid-article-footnotes-refs`)).toContainText("GROBID: Article, footnotes refs");
  // SHOT2
  const path = info.outputPath("article.pdf");
  const code = "import sys; from bibliograph.testing import simple_pdf; sys.stdout.buffer.write(simple_pdf(sys.argv[1]))";
  const env = { ...process.env, PYTHONPATH: "server" };
  writeFileSync(path, execFileSync("uv", ["run", "python", "-c", code, TEXT], { env }));
  const chooser = ann.waitForEvent("filechooser");
  await widget(ann, `${BUTTON}/grobid-standard`).click();
  await (await chooser).setFiles(path);
  await expect(widget(ann, `${CITING}/table`).getByText("Fundamental principles")).toBeVisible();

  const found = await (await ann.request.get(`${ITEMS}/items?limit=200`)).json();
  const wanted = found.items.filter(({ key }) => key === "XGROBID");
  await ann.request.post(`${ITEMS}/deleted-items`, {
    data: Object.fromEntries(wanted.map(({ key, version }) => [key, version]))
  });
  await context.close();
});

test.afterEach(async ({ page }) => {
  await page.request.put("/api/v1/plugins/access_admin/plugin-settings/grobid", {
    data: { address: null, flavors: null }
  });
});
