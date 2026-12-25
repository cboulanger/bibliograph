import { expect, test } from "@playwright/test";
import { choose, chooseItemAction, EDITOR, LIST, login, openLibrary, widget } from "../../../../tests/e2e/helpers.js";

const PANEL = "application/sidebar/folders";
const TREE = `${PANEL}/tree`;

/**
 * The name of a folder in the tree
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} name
 * @returns {import("@playwright/test").Locator}
 */
function folder(page, name) {
  return widget(page, TREE).getByText(name, { exact: true });
}

/**
 * The row of a folder in the tree, with the name and the number of items
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} name
 * @returns {import("@playwright/test").Locator}
 */
function node(page, name) {
  return widget(page, TREE).locator("[data-qx-object-id]").filter({ has: page.getByText(name, { exact: true }) });
}

/**
 * Creates a folder in the open one
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} name
 * @returns {Promise<void>}
 */
async function addFolder(page, name) {
  await widget(page, `${PANEL}/toolbar/add`).click();
  await widget(page, "application/dialog/input").fill(name);
  await widget(page, "application/dialog/ok").click();
  await expect(folder(page, name)).toBeVisible();
}

/**
 * Creates a folder without the user interface, and waits until the application knows it
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} library
 * @param {string} name
 * @returns {Promise<void>}
 */
async function addFolderElsewhere(page, library, name) {
  const response = await page.request.post(`/api/v1/plugins/folders/libraries/${library}/folders`, { data: [{ name }] });
  expect(response.status()).toBe(200);
  await page.waitForFunction(expected => {
    const { folders } = window.bibliograph.plugins.folders.api.state;
    return window.qx.core.Init.getApplication().getManager().store.get(folders)?.some(folder => folder.name === expected);
  }, name);
}

/**
 * Drags with the mouse, in steps that qooxdoo notices. It starts in the middle, because the border of
 * a table column changes the width of the column.
 *
 * @param {import("@playwright/test").Page} page
 * @param {import("@playwright/test").Locator} source
 * @param {import("@playwright/test").Locator} target
 * @param {() => Promise<void>} [beforeDrop] what happens before the button is released
 * @returns {Promise<void>}
 */
async function drag(page, source, target, beforeDrop) {
  let from = null;
  let to = null;
  // The table can be drawing its rows again at this moment
  await expect(async () => {
    [from, to] = [await source.boundingBox({ timeout: 1000 }), await target.boundingBox({ timeout: 1000 })];
    expect(from && to).toBeTruthy();
  }).toPass();
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(from.x + from.width / 2 + 20, from.y + from.height / 2 + 5, { steps: 5 });
  await page.mouse.move(to.x + 10, to.y + to.height / 2, { steps: 10 });
  await beforeDrop?.();
  await page.mouse.up();
}

for (const library of ["books", "remote"]) {
  test(`folders in ${library}`, async ({ page }) => {
    /** @type {string[]} */
    const errors = [];
    page.on("pageerror", error => errors.push(String(error)));
    await login(page, "ann");
    await openLibrary(page, library);
    await addFolder(page, "Alpha");
    await addFolder(page, "Beta");

    // A new item belongs to the open folder
    await folder(page, "Alpha").click();
    await choose(page, `${LIST}/toolbar/add`, "book");
    const title = widget(page, `${EDITOR}/main/field-title`);
    await title.fill("In a folder");
    await title.press("Tab");
    const item = widget(page, `${LIST}/table`).getByText("In a folder", { exact: true });
    await expect(item).toBeVisible();
    await expect(widget(page, `${LIST}/location`)).toHaveText(/› Alpha$/);
    await expect(node(page, "Alpha")).toHaveText(/Alpha1$/);
    await folder(page, "Beta").click();
    await expect(item).toHaveCount(0);

    // Drag it to another folder
    await folder(page, "Alpha").click();
    await expect(item).toBeVisible();
    await drag(page, item, folder(page, "Beta"));
    await expect(item).toHaveCount(0);
    await folder(page, "Beta").click();
    await expect(item).toBeVisible();
    await expect(node(page, "Beta")).toHaveText(/Beta1$/);
    await expect(node(page, "Alpha")).toHaveText(/Alpha$/);

    // Move, rename and delete folders. While the folder is dragged, somebody else adds another one
    await drag(page, folder(page, "Beta"), folder(page, "Alpha"), () => addFolderElsewhere(page, library, "Other"));
    await expect(folder(page, "Other")).toBeVisible();
    await expect
      .poll(async () => {
        const folders = await (await page.request.get(`/api/v1/plugins/folders/libraries/${library}/folders`)).json();
        return folders.find(({ name }) => name === "Beta").parent === folders.find(({ name }) => name === "Alpha").key;
      })
      .toBe(true);
    await expect(folder(page, "Beta")).toBeVisible();
    await choose(page, `${PANEL}/toolbar/menu`, "folders-rename");
    await widget(page, "application/dialog/input").fill("Gamma");
    await widget(page, "application/dialog/ok").click();
    await expect(folder(page, "Gamma")).toBeVisible();

    await item.click();
    await chooseItemAction(page, "folders-remove-items");
    await expect(item).toHaveCount(0);
    await folder(page, "Alpha").click();
    await widget(page, `${PANEL}/toolbar/delete`).click();
    await widget(page, "application/dialog/ok").click();
    await expect(folder(page, "Gamma")).toHaveCount(0);
    await expect(item).toBeVisible();
    expect(errors).toEqual([]);
  });
}
