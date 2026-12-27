import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const SECTION = `${EDITOR}/relations/records`;
const FIND = "application/workspace/references/records-find";
const COMPARE = "application/workspace/references/records-compare";
const KEY = "RECORDS1";
const URL = "/api/v1/plugins/references/libraries/books";

test.afterEach(async ({ page }) => {
  const { version } = await (await page.request.get(`${URL}/items/${KEY}`)).json();
  await page.request.post(`${URL}/deleted-items`, { data: { [KEY]: version } });
});

// The answers are in `web.json` of crossref and openalex. The catalogues do not answer
test("link an item with its records, and take over what is missing", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Carberry", given: "Josiah" }];
  const fields = { title: "Quitte with records", DOI: "10.1000/first", date: "2009" };
  await addItems(page, "books", [{ key: KEY, type: "journalArticle", fields, creators }]);
  await page.evaluate(async search => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.show, { search });
  }, "Quitte");
  await row(page, "Quitte with records").click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText("Quitte with records");
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await expect(widget(page, `${SECTION}/doi/target`)).toHaveText("doi.org/10.1000/first");

  await widget(page, `${SECTION}/find`).click();
  await expect(widget(page, `${FIND}/record-openalex-0`)).toBeVisible();
  await expect(widget(page, `${FIND}/record-crossref-0`)).toBeVisible();
  await expect(widget(page, `${FIND}/message`)).not.toContainText("Waiting");
  await widget(page, `${FIND}/save`).click();
  await expect(widget(page, `${SECTION}/record-1/target`)).toBeVisible();
  await expect(widget(page, SECTION)).toContainText("api.crossref.org/works/10.1000/first");
  await expect(widget(page, SECTION)).toContainText("openalex.org/W1000");
  // The list below does not repeat them
  await expect(widget(page, `${EDITOR}/relations/empty`)).toBeVisible();

  const { statements } = await (await page.request.get(`${URL}/items/${KEY}`)).json();
  const crossref = statements.findIndex(({ object }) => object.includes("crossref"));
  await widget(page, `${SECTION}/record-${crossref}/compare`).click();
  await expect(widget(page, `${COMPARE}/links-creators`)).toBeVisible();
  await expect(widget(page, COMPARE)).toContainText("Carberry, Josiah: ORCID");
  await expect(widget(page, COMPARE)).toContainText("2008-08-14");
  await widget(page, `${COMPARE}/save`).click();
  await expect
    .poll(async () => (await (await page.request.get(`${URL}/items/${KEY}`)).json()).fields)
    .toMatchObject({ date: "2009", title: "Quitte with records", publicationTitle: "Journal of Findings", volume: "5" });
  const item = await (await page.request.get(`${URL}/items/${KEY}`)).json();
  expect(item.creators[0].pids).toEqual(["https://orcid.org/0000-0002-1825-0097"]);

  await widget(page, `${SECTION}/record-1/remove`).click();
  await expect(widget(page, `${SECTION}/record-1`)).toHaveCount(0);
  await expect(widget(page, `${SECTION}/record-0`)).toBeVisible();
});
