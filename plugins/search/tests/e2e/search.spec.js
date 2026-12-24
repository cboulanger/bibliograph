import { expect, test } from "@playwright/test";
import { addItems, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const BOX = "application/sidebar/search";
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

  await widget(page, `${BOX}/save`).click();
  await widget(page, "application/dialog/input").fill("Early aardvarks");
  await widget(page, "application/dialog/ok").click();
  await widget(page, `${BOX}/clear`).click();
  await expect(widget(page, FIELD)).toHaveValue("");
  await expect(row(page, "Aardvark tales")).toBeVisible();

  const saved = widget(page, "application/sidebar/search-saved/list").getByText("Early aardvarks");
  await saved.click();
  await expect(row(page, "Aardvark tales")).toHaveCount(0);
  await expect(widget(page, FIELD)).toHaveValue("aardvark year:1990-1995");
  await widget(page, "application/sidebar/search-saved/delete").click();
  await widget(page, "application/dialog/ok").click();
  await expect(saved).toBeHidden();

  // A click on "All items" ends the search
  await widget(page, "application/sidebar/folders/tree").getByText("All items", { exact: true }).click();
  await expect(row(page, "Aardvark tales")).toBeVisible();
});

test("search in all libraries", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Zebras here" } }]);
  await addItems(page, "remote", [{ type: "book", fields: { title: "Zebras there" } }]);
  await widget(page, FIELD).fill("zebras");
  await widget(page, `${BOX}/all`).click();
  const table = widget(page, "application/workspace/search-all/table");
  await expect(table.getByText("Zebras here")).toBeVisible();
  await table.getByText("Zebras there").dblclick();
  await expect(widget(page, "application/workspace/references/editor/field-title")).toHaveValue("Zebras there");
});
