import { expect, test } from "@playwright/test";
import { addItems, chooseItemAction, EDITOR, LIST, login, openLibrary, row, treeNode, widget } from "../../../../tests/e2e/helpers.js";

const PAGE = `${EDITOR}/locations`;
const SAME_AS = "http://www.w3.org/2002/07/owl#sameAs";

/**
 * Creates a folder without the user interface.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} library
 * @param {string} name
 * @param {string|null} [parent]
 * @returns {Promise<string>} the key
 */
async function addFolder(page, library, name, parent = null) {
  const url = `/api/v1/plugins/folders/libraries/${library}/folders`;
  const [{ key }] = await (await page.request.post(url, { data: [{ name, parent }] })).json();
  return key;
}

test("go through the folders of an item and of its copy", async ({ page }) => {
  await login(page, "ann");
  const teaching = await addFolder(page, "books", "Locations teaching");
  const week = await addFolder(page, "books", "Week <5>", teaching);
  const archive = await addFolder(page, "books", "Locations archive");
  const reading = await addFolder(page, "remote", "Locations reading");
  const title = "In several places";
  await addItems(page, "books", [{ key: "LOCATED", type: "book", fields: { title }, folders: [week, archive] }]);
  const same = [{ predicate: SAME_AS, kind: "item", object: "books/LOCATED" }];
  await addItems(page, "remote", [{ key: "LOCATEDCOPY", type: "book", fields: { title }, folders: [reading], statements: same }]);

  await openLibrary(page, "books");
  await treeNode(page, "books", archive).click();
  await row(page, title).click();
  await widget(page, `${EDITOR}/toolbar/locations`).click();
  await expect(widget(page, `${PAGE}/group-0/relation`)).toHaveText("This library");
  await expect(widget(page, `${PAGE}/line-0`)).toContainText("Locations archive");
  await expect(widget(page, `${PAGE}/line-0/note`)).toHaveText("Open now");
  await expect(widget(page, `${PAGE}/line-1`)).toContainText("Locations teaching › Week <5>");
  await expect(widget(page, `${PAGE}/group-1/name`)).toHaveText("Remote books");
  await expect(widget(page, `${PAGE}/group-1/relation`)).toHaveText("is the same as, linked from there");

  // Another folder of the same library. The item stays selected
  await widget(page, `${PAGE}/line-1`).click();
  await expect(widget(page, `${PAGE}/line-1/note`)).toHaveText("Open now");
  await expect(widget(page, `${PAGE}/line-0/note`)).toBeHidden();
  await expect(row(page, title)).toBeVisible();
  await expect(widget(page, `${EDITOR}/title`)).toContainText(title);

  // The folder of the copy, and back with the keyboard
  await widget(page, `${PAGE}/line-2`).click();
  await expect(widget(page, "application/workspace/references/list/location/library")).toContainText("Remote books");
  await expect(widget(page, `${PAGE}/group-1/name`)).toHaveText("Books");
  await expect(widget(page, `${PAGE}/group-1/relation`)).toHaveText("is the same as");
  await expect(widget(page, `${PAGE}/line-0/note`)).toHaveText("Open now");
  await expect(row(page, title)).toBeVisible();
  await widget(page, `${PAGE}/line-2`).focus();
  await page.keyboard.press("Enter");
  await expect(widget(page, "application/workspace/references/list/location/library")).toHaveText(/^Books/);
  await expect(widget(page, `${PAGE}/line-1/note`)).toHaveText("Open now");

  // The relation is folded on "Relations", with a link to this page
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await expect(widget(page, `${EDITOR}/relations/incoming-0`)).toHaveCount(0);
  await widget(page, `${EDITOR}/relations/incoming-elsewhere-0`).click();
  await expect(widget(page, `${PAGE}/line-1/note`)).toBeVisible();
});

test("an item without folders and copies", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ key: "UNLOCATED", type: "book", fields: { title: "Nowhere in particular" } }]);
  await page.evaluate(async search => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.show, { search });
  }, "Nowhere in particular");
  await row(page, "Nowhere in particular").click();
  await widget(page, `${EDITOR}/toolbar/locations`).click();
  await expect(widget(page, `${PAGE}/line-0`)).toContainText("All items");
  await expect(widget(page, `${PAGE}/line-0/note`)).toHaveText("Not in a folder");
  await widget(page, `${PAGE}/line-0`).click();
  await expect(widget(page, `${PAGE}/line-0/note`)).toHaveText("Not in a folder. Open now");

  // Folders that others add appear
  const folder = await addFolder(page, "books", "Locations later");
  await page.request.post("/api/v1/plugins/folders/libraries/books/membership", { data: { items: ["UNLOCATED"], add: [folder] } });
  await expect(widget(page, `${PAGE}/line-0`)).toContainText("Locations later");
});

/**
 * Selects an item in the open library, and opens the page.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} key
 * @returns {Promise<void>}
 */
async function openPage(page, key) {
  await page.evaluate(async item => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.select, [item]);
  }, key);
  await widget(page, `${EDITOR}/toolbar/locations`).click();
}

test("update the copies of an item, and undo it", async ({ page }) => {
  await login(page, "ann");
  const pid = "https://d-nb.info/gnd/118575147";
  const person = { role: "author", family: "Luhmann", given: "Niklas" };
  const same = [{ predicate: SAME_AS, kind: "item", object: "books/DRIFT" }];
  await addItems(page, "books", [
    { key: "DRIFT", type: "book", fields: { title: "Drifting <apart>", date: "1972", publisher: "Rowohlt" }, creators: [{ ...person, given: "N." }] }
  ]);
  await addItems(page, "remote", [
    { key: "DRIFTED", type: "book", fields: { title: "Drifting", date: "1987" }, creators: [{ ...person, pids: [pid] }], statements: same }
  ]);
  await openLibrary(page, "books");
  await openPage(page, "DRIFT");
  await expect(widget(page, `${PAGE}/group-0/state`)).toContainText("Outdated: Persons · Differs: Date");
  await expect(widget(page, `${PAGE}/group-1/state`)).toContainText("Outdated: Publisher · Differs: Title, Date");
  await expect(widget(page, `${PAGE}/count`)).toHaveText("4 fields differ: 3 with a suggestion, 1 needs your choice.");

  const dialog = `${PAGE}/update/window`;
  await widget(page, `${PAGE}/update`).click();
  await expect(widget(page, `${dialog}/title-reason/text`)).toHaveText("Most complete");
  await expect(widget(page, `${dialog}/creators-reason/text`)).toHaveText("Linked with GND, in Remote books");
  await expect(widget(page, `${dialog}/publisher-reason/text`)).toHaveText("Missing in Remote books");
  await expect(widget(page, `${dialog}/date-reason/text`)).toHaveText("Different. Please choose");
  await expect(widget(page, `${dialog}/title-0/text`)).toHaveText("Drifting <apart>");
  await expect(widget(page, `${dialog}/summary`)).toContainText("1 field changes: Persons.");
  await widget(page, `${dialog}/title-1`).click();
  await expect(widget(page, `${dialog}/title-reason/text`)).toHaveText("Your choice");
  await widget(page, `${dialog}/copy-0/all`).click();
  await expect(widget(page, `${dialog}/update`)).toHaveText("Update 1 copy");
  await widget(page, `${dialog}/creators-1`).click();
  await widget(page, `${dialog}/date-reason/leave`).click();
  await expect(widget(page, `${dialog}/date-reason/text`)).toHaveText("Stays different");
  await expect(widget(page, `${dialog}/update`)).toHaveText("Update 2 copies");
  await widget(page, `${dialog}/update`).click();

  await expect(widget(page, `${PAGE}/updated/text`)).toHaveText("2 copies were updated.");
  await expect(widget(page, `${PAGE}/group-0/state`)).toContainText("Up to date");
  await expect(widget(page, `${PAGE}/left`)).toContainText("Left different: Date");
  await expect(widget(page, `${PAGE}/update`)).toBeHidden();
  const copy = await (await page.request.get("/api/v1/plugins/references/libraries/remote/items/DRIFTED")).json();
  expect([copy.fields.title, copy.fields.publisher, copy.fields.date]).toEqual(["Drifting <apart>", "Rowohlt", "1987"]);

  await widget(page, `${PAGE}/left/again`).click();
  await expect(widget(page, `${PAGE}/count`)).toHaveText("1 field differs: 1 needs your choice.");
  await widget(page, `${PAGE}/updated/undo`).click();
  await expect(widget(page, `${PAGE}/updated/text`)).toHaveText("The update was undone.");
  await expect(widget(page, `${PAGE}/count`)).toHaveText("4 fields differ: 3 with a suggestion, 1 needs your choice.");
});

test("copies that the user cannot change", async ({ page, browser }) => {
  await login(page, "ann");
  const same = [{ predicate: SAME_AS, kind: "item", object: "books/LOCKED" }];
  await addItems(page, "books", [{ key: "LOCKED", type: "book", fields: { title: "Locked" } }]);
  await addItems(page, "remote", [{ key: "LOCKEDCOPY", type: "book", fields: { title: "Locked", publisher: "Rowohlt" }, statements: same }]);
  const bob = await (await browser.newContext()).newPage();
  await login(bob, "bob");
  await openLibrary(bob, "books");
  await openPage(bob, "LOCKED");
  await expect(widget(bob, `${PAGE}/group-1/state`)).toContainText("Newest");
  await expect(widget(bob, `${PAGE}/locked`)).toContainText("because you cannot change their libraries: Books");
  await expect(widget(bob, `${PAGE}/update`)).toBeHidden();
});

test("update the copies of many items", async ({ page }) => {
  await login(page, "ann");
  const copyOf = key => [{ predicate: SAME_AS, kind: "item", object: `books/${key}` }];
  const book = (key, title, fields, statements = []) => ({ key, type: "book", fields: { title, ...fields }, statements });
  await addItems(page, "books", [
    book("MANYA", "Many copies one", { publisher: "Rowohlt" }),
    book("MANYB", "Many copies two", { date: "1972" }),
    book("MANYC", "Many copies three", { date: "1972" }),
    book("MANYD", "Many copies four", {})
  ]);
  await addItems(page, "remote", [
    book("MANYA2", "Many copies one", {}, copyOf("MANYA")),
    book("MANYB2", "Many copies two", { date: "1972-05" }, copyOf("MANYB")),
    book("MANYC2", "Many copies three", { date: "1987" }, copyOf("MANYC")),
    book("MANYD2", "Many copies four", {}, copyOf("MANYD"))
  ]);
  await openLibrary(page, "books");
  await treeNode(page, "books", "locations-different").click();
  await expect(widget(page, `${LIST}/location`)).toContainText("› Different copies");
  await expect(row(page, "Many copies two")).toBeVisible();
  await expect(row(page, "Many copies four")).toHaveCount(0);

  await page.evaluate(async items => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.select, items);
  }, ["MANYA", "MANYB", "MANYC"]);
  await chooseItemAction(page, "locations-update");
  const dialog = `${LIST}/toolbar/menu/locations-update/window`;
  await expect(widget(page, `${dialog}/clearCount`)).toHaveText("1 item");
  await expect(widget(page, `${dialog}/completeCount`)).toHaveText("1 item");
  await expect(widget(page, `${dialog}/openCount`)).toHaveText("1 item");
  await expect(widget(page, `${dialog}/library-0`)).toContainText("Books");
  await expect(widget(page, `${dialog}/library-0-count`)).toHaveText("0 items change");
  await expect(widget(page, `${dialog}/library-1-count`)).toHaveText("1 item changes");
  await expect(widget(page, `${dialog}/update`)).toHaveText("Update 1 item");
  await widget(page, `${dialog}/complete`).click();
  await expect(widget(page, `${dialog}/library-0-count`)).toHaveText("1 item changes");
  await expect(widget(page, `${dialog}/update`)).toHaveText("Update 2 items");
  await widget(page, `${dialog}/library-0`).click();
  await expect(widget(page, `${dialog}/update`)).toHaveText("Update 1 item");
  await widget(page, `${dialog}/library-0`).click();
  await widget(page, `${dialog}/update`).click();

  await expect(widget(page, "application/dialog/message")).toHaveText("The copies of 2 items were updated.");
  await page.keyboard.press("Enter");
  await expect(row(page, "Many copies one")).toHaveCount(0);
  await expect(row(page, "Many copies two")).toHaveCount(0);
  await expect(row(page, "Many copies three")).toBeVisible();
  const read = async (library, key) => (await (await page.request.get(`/api/v1/plugins/references/libraries/${library}/items/${key}`)).json()).fields;
  expect((await read("remote", "MANYA2")).publisher).toBe("Rowohlt");
  expect((await read("books", "MANYB")).date).toBe("1972-05");

  // A change in another library is noticed too
  const { version } = await (await page.request.get("/api/v1/plugins/references/libraries/remote/items/MANYC2")).json();
  await addItems(page, "remote", [{ key: "MANYC2", version, fields: { date: "1972" } }]);
  await expect(row(page, "Many copies three")).toHaveCount(0);
});
