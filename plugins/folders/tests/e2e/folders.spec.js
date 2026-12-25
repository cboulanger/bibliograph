import { expect, test } from "@playwright/test";
import { choose, chooseItemAction, EDITOR, LIST, login, openLibrary, PROJECTS, treeNode, widget } from "../../../../tests/e2e/helpers.js";

const PANEL = "application/sidebar/folders";

/**
 * The name of a folder of a library in the tree
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} library
 * @param {string} name
 * @returns {import("@playwright/test").Locator}
 */
function folderOf(page, library, name) {
  return page.locator(`[data-qx-object-id*="/tree/${library}/"]`).getByText(name, { exact: true });
}

/**
 * The row of a folder in the tree, with the name and the number of items
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} library
 * @param {string} name
 * @returns {import("@playwright/test").Locator}
 */
function nodeOf(page, library, name) {
  return page.locator(`[data-qx-object-id*="/tree/${library}/"]`).filter({ has: page.getByText(name, { exact: true }) });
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
 * Clicks on the symbol beside a library that shows or hides its folders
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} library
 * @returns {Promise<void>}
 */
async function toggleNode(page, library) {
  const id = await treeNode(page, library).getAttribute("data-qx-object-id");
  const symbol = await page.evaluateHandle(
    name => window.qx.core.Id.getQxObject(name).getChildControl("open").getContentElement().getDomElement(),
    id
  );
  await symbol.asElement().click();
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
    const folder = name => folderOf(page, library, name);
    const node = name => nodeOf(page, library, name);
    page.on("pageerror", error => errors.push(String(error)));
    await login(page, "ann");
    await openLibrary(page, library);
    await addFolder(page, "Alpha");
    await expect(folder("Alpha")).toBeVisible();
    await addFolder(page, "Beta");
    await expect(folder("Beta")).toBeVisible();

    // A new item belongs to the open folder
    await folder("Alpha").click();
    await choose(page, `${LIST}/toolbar/add`, "book");
    const title = widget(page, `${EDITOR}/main/field-title`);
    await title.fill("In a folder");
    await title.press("Tab");
    const item = widget(page, `${LIST}/table`).getByText("In a folder", { exact: true });
    await expect(item).toBeVisible();
    await expect(widget(page, `${LIST}/location`)).toHaveText(/› Alpha$/);
    await expect(node("Alpha")).toHaveText(/Alpha1$/);
    await folder("Beta").click();
    await expect(item).toHaveCount(0);

    // Drag it to another folder
    await folder("Alpha").click();
    await expect(item).toBeVisible();
    await drag(page, item, folder("Beta"));
    await expect(item).toHaveCount(0);
    await folder("Beta").click();
    await expect(item).toBeVisible();
    await expect(node("Beta")).toHaveText(/Beta1$/);
    await expect(node("Alpha")).toHaveText(/Alpha$/);

    // Move, rename and delete folders. While the folder is dragged, somebody else adds another one
    await drag(page, folder("Beta"), folder("Alpha"), () => addFolderElsewhere(page, library, "Other"));
    await expect(folder("Other")).toBeVisible();
    await expect
      .poll(async () => {
        const folders = await (await page.request.get(`/api/v1/plugins/folders/libraries/${library}/folders`)).json();
        return folders.find(({ name }) => name === "Beta").parent === folders.find(({ name }) => name === "Alpha").key;
      })
      .toBe(true);
    await expect(folder("Beta")).toBeVisible();
    await choose(page, `${PANEL}/toolbar/menu`, "folders-rename");
    await widget(page, "application/dialog/input").fill("Gamma");
    await widget(page, "application/dialog/ok").click();
    await expect(folder("Gamma")).toBeVisible();

    await item.click();
    await chooseItemAction(page, "folders-remove-items");
    await expect(item).toHaveCount(0);
    await folder("Alpha").click();
    await widget(page, `${PANEL}/toolbar/delete`).click();
    await widget(page, "application/dialog/ok").click();
    await expect(folder("Gamma")).toHaveCount(0);
    await expect(item).toBeVisible();
    expect(errors).toEqual([]);
  });
}

test("projects contain libraries with their folders", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const header = page.locator(`[data-qx-object-id^="${PROJECTS}/"][data-qx-object-id$="/toggle"]`).filter({ hasText: /Project$/ });
  await expect(header).toHaveAttribute("aria-expanded", "true");
  await expect(treeNode(page, "books")).toHaveCount(1);
  await expect(treeNode(page, "remote")).toBeVisible();
  await expect(treeNode(page, "old")).toBeVisible();

  // The folders of another library appear without opening it
  const response = await page.request.post("/api/v1/plugins/folders/libraries/remote/folders", { data: [{ name: "Unopened" }] });
  const [{ key }] = await response.json();
  const inside = treeNode(page, "remote", key);
  await expect(inside).toHaveCount(0);
  await toggleNode(page, "remote");
  await expect(inside).toBeVisible();
  await expect(widget(page, "application/toolbar/library")).toHaveText("Books");

  // Changes of others appear there too
  const [{ key: later }] = await (
    await page.request.post("/api/v1/plugins/folders/libraries/remote/folders", { data: [{ name: "Later" }] })
  ).json();
  await expect(treeNode(page, "remote", later)).toBeVisible();

  // A click on a folder opens its library
  await inside.click();
  await expect(widget(page, "application/toolbar/library")).toHaveText("Remote books");
  await expect(widget(page, `${LIST}/location`)).toHaveText(/› Unopened$/);

  // The button in the header closes the libraries of its project, and they stay closed when something changes
  const project = (await treeNode(page, "remote").getAttribute("data-qx-object-id")).replace(/\/tree\/.*/, "");
  await widget(page, `${project}/collapse`).click();
  await expect(inside).toBeHidden();
  await addFolderElsewhere(page, "remote", "Even later");
  await expect(inside).toBeHidden();
  await expect(treeNode(page, "books")).toBeVisible();

  // The header closes the panel
  await widget(page, `${project}/toggle`).click();
  await expect(treeNode(page, "books")).toBeHidden();
  await expect(treeNode(page, "old")).toBeVisible();
  await widget(page, `${project}/toggle`).click();
  await expect(treeNode(page, "books")).toBeVisible();
});
