import { expect, test } from "@playwright/test";
import { addItems, choose, chooseAlternative, EDITOR, login, openLibrary, PROJECTS, row, treeNode, widget } from "../../../../tests/e2e/helpers.js";

const BOX = "application/toolbar/end/search";
const FOLDERS = "application/sidebar/folders";
const FIELD = `${BOX}/text`;

/**
 * Enters a search and starts it
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} text
 * @returns {Promise<void>}
 */
async function search(page, text) {
  await widget(page, FIELD).fill(text);
  await widget(page, FIELD).press("Enter");
}

test("search in a library, saved searches", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [
    { type: "book", fields: { title: "Aardvarks", date: "1990" } },
    { type: "book", fields: { title: "Aardvark tales", date: "2000" } }
  ]);
  await search(page, "aardvark year:1990-1995");
  await expect(row(page, "Aardvarks")).toBeVisible();
  await expect(row(page, "Aardvark tales")).toHaveCount(0);

  // Mistakes are reported, and the table stays
  await search(page, "nofield:x");
  await expect(widget(page, "application/dialog/message")).toContainText("nofield");
  await widget(page, "application/dialog/ok").click();
  await expect(row(page, "Aardvarks")).toBeVisible();

  await chooseAlternative(page, `${BOX}/find`, "search-save");
  await widget(page, "application/dialog/input").fill("Early aardvarks");
  await widget(page, "application/dialog/ok").click();
  await widget(page, `${BOX}/clear`).click();
  await expect(widget(page, FIELD)).toHaveValue("");
  await expect(widget(page, `${BOX}/clear`)).toBeHidden();
  await expect(row(page, "Aardvark tales")).toBeVisible();

  const saved = widget(page, PROJECTS).getByText("Early aardvarks");
  await saved.click();
  await expect(row(page, "Aardvark tales")).toHaveCount(0);
  await expect(widget(page, FIELD)).toHaveValue("aardvark year:1990-1995");
  await choose(page, `${FOLDERS}/toolbar/menu`, "search-delete");
  await widget(page, "application/dialog/ok").click();
  await expect(saved).toHaveCount(0);

  // A click on the library ends the search
  await treeNode(page, "books").click();
  await expect(row(page, "Aardvark tales")).toBeVisible();
});

test("search in all libraries", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Zebras here" } }]);
  await addItems(page, "remote", [{ type: "book", fields: { title: "Zebras there" } }]);
  await widget(page, FIELD).fill("zebras");
  await chooseAlternative(page, `${BOX}/find`, "search-all");
  const table = widget(page, `${BOX}/window/table`);
  await expect(table.getByText("Zebras here")).toBeVisible();
  await table.getByText("Zebras there").dblclick();
  await expect(widget(page, `${EDITOR}/main/field-title`)).toHaveValue("Zebras there");
});
