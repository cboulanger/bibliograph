import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const CHOOSER = "application/workspace/references/authorities";

// The answers are in `web.json`
test("link an author with Wikidata", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Stinkney", given: "J." }];
  await addItems(page, "books", [{ type: "book", fields: { title: "Linked with Wikidata" }, creators }]);
  await row(page, "Linked with Wikidata").click();
  await widget(page, `${EDITOR}/main/creators/choose-0`).click();
  await widget(page, `${CHOOSER}/source`).click();
  await page.getByText("Wikidata", { exact: true }).last().click();
  const list = widget(page, `${CHOOSER}/list`);
  await expect(list).toContainText("* 1929, professor of psychoceramics");
  await list.getByText("Carberry, Josiah Stinkney").click();
  await widget(page, `${CHOOSER}/link`).click();
  await expect(widget(page, `${EDITOR}/main/creators/link-0`)).toContainText("Carberry, Josiah Stinkney");
  await expect(row(page, "Carberry, Josiah Stinkney")).toBeVisible();
});
