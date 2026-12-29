import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, widget } from "../../../../tests/e2e/helpers.js";

const PAGE = `${EDITOR}/duplicates`;

/**
 * @param {string} key
 * @param {string} title
 * @param {string} [year]
 * @returns {Record<string, unknown>}
 */
function book(key, title, year = "1972") {
  const creators = [{ role: "author", family: "Duplicator", given: "Dora" }];
  return { key, type: "book", fields: { title, date: year }, creators };
}

/**
 * Selects an item in the open library.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} key
 * @returns {Promise<void>}
 */
async function select(page, key) {
  await page.evaluate(async item => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.select, [item]);
  }, key);
}

test("find duplicates in all libraries, and mark some as not the same", async ({ page }) => {
  await login(page, "ann");
  const title = "Finding things twice";
  await addItems(page, "books", [
    book("DUPA", title),
    book("DUPB", `${title}: With a subtitle`),
    book("DUPC", "Finding thinks twice"),
    book("DUPD", title, "1999")
  ]);
  await addItems(page, "remote", [book("DUPE", title)]);
  await openLibrary(page, "books");
  await select(page, "DUPA");

  // The number appears before the page is opened
  await expect(widget(page, `${EDITOR}/toolbar/duplicates`)).toContainText("3");
  await widget(page, `${EDITOR}/toolbar/duplicates`).click();
  await expect(widget(page, `${PAGE}/group-0/name`)).toHaveText("Books");
  await expect(widget(page, `${PAGE}/line-0`)).toContainText("With a subtitle");
  await expect(widget(page, `${PAGE}/line-0/note`)).toHaveText("Same title, author and year");
  await expect(widget(page, `${PAGE}/line-1/note`)).toHaveText("Possible: almost the same title");
  await expect(widget(page, `${PAGE}/group-1/name`)).toHaveText("Remote books");
  await expect(widget(page, `${PAGE}/count`)).toHaveText("2 selected");

  // Only what is ticked
  await widget(page, `${PAGE}/line-0/tick`).click();
  await widget(page, `${PAGE}/line-1/tick`).click();
  await widget(page, `${PAGE}/line-2/tick`).click();
  await expect(widget(page, `${PAGE}/count`)).toHaveText("1 selected");
  await widget(page, `${PAGE}/different`).click();
  await expect(widget(page, `${PAGE}/marked/heading`)).toContainText("Marked as not the same (1)");
  await expect(widget(page, `${EDITOR}/toolbar/duplicates`)).toContainText("2");
  await expect(widget(page, `${PAGE}/count`)).toHaveText("0 selected");
  await widget(page, `${PAGE}/marked/heading`).click();
  await expect(widget(page, `${PAGE}/marked-0`)).toContainText("Finding thinks twice");
  await widget(page, `${PAGE}/marked-0/action`).click();
  await expect(widget(page, `${PAGE}/marked`)).toHaveCount(0);
  await expect(widget(page, `${PAGE}/line-1`)).toContainText("Finding thinks twice");

  // Other editions are folded
  await expect(widget(page, `${PAGE}/editions-0`)).toHaveCount(0);
  await widget(page, `${PAGE}/editions/heading`).click();
  await expect(widget(page, `${PAGE}/editions-0`)).toContainText("(1999)");

  // Look at the item in the other library
  await widget(page, `${PAGE}/line-2/open`).click();
  await expect(widget(page, "application/workspace/references/list/location/library")).toContainText("Remote books");
  await expect(widget(page, `${PAGE}/group-0/name`)).toHaveText("Books");
  await expect(widget(page, `${PAGE}/count`)).toHaveText("2 selected");
});

test("an item without duplicates, until somebody adds one", async ({ page }) => {
  await login(page, "ann");
  await addItems(page, "books", [book("DUPONLY", "There is only one of this kind")]);
  await openLibrary(page, "books");
  await select(page, "DUPONLY");
  await widget(page, `${EDITOR}/toolbar/duplicates`).click();
  await expect(widget(page, `${PAGE}/message`)).toHaveText("No duplicates were found.");
  await expect(widget(page, `${PAGE}/different`)).toBeHidden();
  const same = [{ predicate: "http://www.w3.org/2002/07/owl#sameAs", kind: "item", object: "books/DUPONLY" }];
  await addItems(page, "remote", [{ ...book("DUPLINKED", "There is only one of this kind"), statements: same }]);
  await widget(page, `${PAGE}/linked/link`).click();
  await expect(widget(page, `${EDITOR}/locations/group-1/name`)).toHaveText("Remote books");
});
