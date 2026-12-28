import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, treeNode, widget } from "../../../../tests/e2e/helpers.js";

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
