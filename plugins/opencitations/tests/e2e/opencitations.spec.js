import { expect, test } from "@playwright/test";
import { addItems, chooseItemAction, EDITOR, LIST, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const WINDOW = `${LIST}/toolbar/menu/citation_data/window`;
const PAGE = `${EDITOR}/relations`;
const KEYS = ["OCCITING", "OCCITED"];

test.afterEach(async ({ page }) => {
  const url = "/api/v1/plugins/references/libraries/books";
  const versions = {};
  for (const key of KEYS) {
    versions[key] = (await (await page.request.get(`${url}/items/${key}`)).json()).version;
  }
  await page.request.post(`${url}/deleted-items`, { data: versions });
});

// The answers are in `web.json`
test("find citations of an item and add them as relations", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [
    { key: KEYS[0], type: "journalArticle", fields: { title: "Zitrone citing", DOI: "10.5555/citing" } },
    { key: KEYS[1], type: "journalArticle", fields: { title: "Zitrone cited", DOI: "10.5555/cited" } }
  ]);
  // The table creates only the rows that fit, and other tests add items to the same library
  await page.evaluate(async search => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.show, { search });
  }, "Zitrone");
  await row(page, "Zitrone citing").click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText("Zitrone citing");
  await chooseItemAction(page, "citation_data");
  await expect(widget(page, `${WINDOW}/subject`)).toHaveText("Zitrone citing");
  await page.evaluate(id => {
    const box = window.qx.core.Id.getQxObject(id);
    box.setSelection([box.getChildren().find(item => item.getModel() === "opencitations")]);
  }, `${WINDOW}/source`);
  await widget(page, `${WINDOW}/find`).click();
  await expect(widget(page, `${WINDOW}/message`)).toContainText("New citations between items of the library: 1.");
  await expect(widget(page, `${WINDOW}/message`)).toContainText("1 are cited, 1 cite.");
  const table = widget(page, `${WINDOW}/table`);
  await expect(table.getByText("Carberry, Institute Of Findings (2019): A Publication Elsewhere")).toBeVisible();

  // Only the one between the two items is selected at first
  await widget(page, `${WINDOW}/add`).click();
  await expect(widget(page, `${WINDOW}/message`)).toHaveText("Relations that were added: 1.");
  await table.getByText("A Publication Elsewhere").click();
  await widget(page, `${WINDOW}/add`).click();
  await expect(table.getByText("A Publication Elsewhere")).toHaveCount(0);
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).close(), WINDOW);

  // "Relations" folds the citations and leads to the page with the list
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await expect(widget(page, `${PAGE}/heading-0`)).toContainText("cites");
  await expect(widget(page, `${PAGE}/relation-0`)).toHaveCount(0);
  await widget(page, `${PAGE}/heading-0`).click();
  await expect(widget(page, `${PAGE}/relation-0/target`)).toContainText("Zitrone cited");
  await expect(widget(page, `${PAGE}/relation-1/target`)).toContainText("https://doi.org/10.5555/elsewhere");
  await widget(page, `${PAGE}/elsewhere-0`).click();
  const list = widget(page, `${EDITOR}/citation_links-citing/table`);
  await expect(list.getByText("Zitrone cited")).toBeVisible();
  await expect(list.getByText("https://doi.org/10.5555/elsewhere")).toBeVisible();
  // The page opens the same window
  await widget(page, `${EDITOR}/citation_links-citing/citation_data`).click();
  await expect(widget(page, `${WINDOW}/subject`)).toBeVisible();
});
