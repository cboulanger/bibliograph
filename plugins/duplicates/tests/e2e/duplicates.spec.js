import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, treeNode, widget } from "../../../../tests/e2e/helpers.js";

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

test("compare and merge items of two libraries, and undo it", async ({ page }) => {
  await login(page, "ann");
  const title = "Merging things into one";
  await addItems(page, "books", [
    { ...book("MRGA", title), tags: ["one"] },
    { ...book("MRGB", title), fields: { title: `${title}: Subtitle`, date: "1972", publisher: "Rowohlt" }, tags: ["two"] },
    { key: "MRGN", type: "note", parent: "MRGB", fields: { note: "<p>Text</p>" } }
  ]);
  await addItems(page, "remote", [{ ...book("MRGC", title), fields: { title, date: "1972", publisher: "Rororo" } }]);
  await openLibrary(page, "books");
  await select(page, "MRGA");
  await widget(page, `${EDITOR}/toolbar/duplicates`).click();
  await expect(widget(page, `${PAGE}/count`)).toHaveText("2 selected");
  await widget(page, `${PAGE}/merge`).click();

  const window = `${PAGE}/merge/window`;
  await expect(widget(page, `${window}/item-0/keep`)).toContainText("Keep this item");
  await expect(widget(page, `${window}/item-1/keep`)).toContainText("Into the trash");
  await expect(widget(page, `${window}/item-2/take`)).toContainText("Take over the values");
  await expect(widget(page, `${window}/publisher-0`)).toContainText("(empty)");
  const summary = widget(page, `${window}/summary`);
  await expect(summary).toContainText("What belongs to it moves to the item that you keep: 1 tag, 1 note.");
  await expect(summary).toContainText("All 2 items that remain are related to each other");

  // The summary follows what the user chooses
  await expect(summary).toContainText("1 item goes into the trash. What belongs to it moves to the item that you keep: 1 tag, 1 note. 1 field changes.");
  await widget(page, `${window}/title-1`).click();
  await expect(summary).toContainText("2 fields change.");
  await widget(page, `${window}/item-2/take`).click();
  await expect(summary).toContainText("It keeps its own values.");
  await widget(page, `${window}/item-1/keep`).click();
  await expect(widget(page, `${window}/item-0/keep`)).toContainText("Into the trash");
  await widget(page, `${window}/merge`).click();

  // The item that remains is in the editor
  await expect(widget(page, `${PAGE}/merged/text`)).toHaveText("Merged. 1 item is in the trash. 2 items in different libraries are related to each other.");
  await expect(widget(page, EDITOR)).toContainText("Subtitle");
  await expect(widget(page, `${PAGE}/linked/heading`)).toContainText("Already linked (1)");
  const read = async (library, key) =>
    await page.evaluate(async path => await (await fetch(path)).json(), `/api/v1/plugins/references/libraries/${library}/items/${key}`);
  expect((await read("books", "MRGB")).tags).toEqual(["two", "one"]);
  expect((await read("books", "MRGA")).trashed).toBe(true);
  expect((await read("remote", "MRGC")).fields.publisher).toBe("Rororo");

  await widget(page, `${PAGE}/merged/undo`).click();
  await expect(widget(page, `${PAGE}/merged/text`)).toHaveText("The merger was undone.");
  await expect(widget(page, `${PAGE}/count`)).toHaveText("2 selected");
  expect((await read("books", "MRGA")).trashed).toBe(false);
  expect((await read("books", "MRGB")).tags).toEqual(["two"]);

  // Another item has nothing to do with it
  await select(page, "MRGB");
  await expect(widget(page, `${PAGE}/merged`)).toBeHidden();
});

test("merging starts again if somebody has changed an item", async ({ page }) => {
  await login(page, "ann");
  await addItems(page, "books", [book("MRGX", "Somebody else is faster"), book("MRGY", "Somebody else is faster")]);
  await openLibrary(page, "books");
  await select(page, "MRGX");
  await widget(page, `${EDITOR}/toolbar/duplicates`).click();
  await widget(page, `${PAGE}/merge`).click();
  const window = `${PAGE}/merge/window`;
  await expect(widget(page, `${window}/message`)).toHaveText("The items do not differ.");
  const { version } = await page.evaluate(async () => await (await fetch("/api/v1/plugins/references/libraries/books/items/MRGY")).json());
  await addItems(page, "books", [{ key: "MRGY", version, fields: { publisher: "Rowohlt" } }]);
  await widget(page, `${window}/merge`).click();
  await expect(widget(page, `${window}/message`)).toHaveText("Somebody else has changed one of the items in the meantime");
  await expect(widget(page, `${window}/publisher-1`)).toContainText("Rowohlt");
  await widget(page, `${window}/merge`).click();
  await expect(widget(page, `${PAGE}/merged/text`)).toHaveText("Merged. 1 item is in the trash.");
});

test("all duplicates of a library", async ({ page }) => {
  /** @type {string[]} */
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  await login(page, "ann");
  await addItems(page, "books", [
    book("DUPVA", "Overview of everything"),
    book("DUPVB", "Overview of everything: With a subtitle"),
    book("DUPVC", "Not twice in the overview")
  ]);
  await openLibrary(page, "books");
  await treeNode(page, "books", "duplicates").click();
  await expect(widget(page, "application/workspace/references/list/location")).toContainText("› Duplicates");
  await expect(row(page, "Overview of everything: With a subtitle")).toBeVisible();
  await expect(row(page, "Not twice in the overview")).toHaveCount(0);

  // A search stays among them
  await page.evaluate(async () => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.search.api.actions.find, "overview");
  });
  await expect(widget(page, "application/workspace/references/list/location")).toContainText("› Duplicates");
  await expect(row(page, "Not twice in the overview")).toHaveCount(0);

  // What was merged disappears from the table, but the item that remains stays in the editor
  await row(page, "Overview of everything: With a subtitle").click();
  await widget(page, `${EDITOR}/toolbar/duplicates`).click();
  await widget(page, `${PAGE}/merge`).click();
  await expect(widget(page, `${PAGE}/merge/window/title-0`)).toBeVisible();
  await widget(page, `${PAGE}/merge/window/merge`).click();
  await expect(widget(page, `${PAGE}/merged/text`)).toHaveText("Merged. 1 item is in the trash.");
  await expect(row(page, "Overview of everything")).toHaveCount(0);
  await expect(widget(page, `${PAGE}/merged/undo`)).toBeVisible();
  await widget(page, `${PAGE}/merged/undo`).click();
  await expect(row(page, "Overview of everything: With a subtitle")).toBeVisible();
  expect(errors).toEqual([]);
});
