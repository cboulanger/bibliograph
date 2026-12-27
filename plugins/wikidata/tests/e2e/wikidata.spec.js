import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const LINKS = "application/workspace/references/authorities";
const PERSON = `${EDITOR}/main/creators`;

// The answers are in `web.json`. They name no entry of the other files, whose tests run at the same time
test("link an author with Wikidata", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Stinkney", given: "J." }];
  await addItems(page, "books", [{ type: "book", fields: { title: "Linked with Wikidata" }, creators }]);
  // The table creates only the rows that fit, and other tests add items to the same library
  await page.evaluate(async search => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.show, { search });
  }, "Stinkney");
  await row(page, "Linked with Wikidata").click();
  await widget(page, `${PERSON}/links-0`).click();
  await widget(page, `${LINKS}/source`).click();
  await page.getByText("Wikidata", { exact: true }).last().click();
  await expect(widget(page, `${LINKS}/found-0/name`)).toHaveText("Carberry, Josiah Stinkney");
  await expect(widget(page, `${LINKS}/found-0/note`)).toContainText("* 1929, professor of psychoceramics");
  await widget(page, `${LINKS}/found-0/add`).click();
  await expect(widget(page, `${LINKS}/linked-0/address`)).toHaveText("http://www.wikidata.org/entity/Q900001");
  await widget(page, `${LINKS}/save`).click();
  await expect(widget(page, `${PERSON}/linked-0/name`)).toHaveText("Carberry, Josiah Stinkney");
  await expect(widget(page, `${PERSON}/linked-0/file-0`)).toContainText("Wikidata");
});
