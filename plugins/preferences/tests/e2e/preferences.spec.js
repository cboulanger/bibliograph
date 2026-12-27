import { expect, test } from "@playwright/test";
import { choose, LIST, login, logout, widget } from "../../../../tests/e2e/helpers.js";

const USER = "application/toolbar/user";
const LANGUAGE = `${USER}/preferences/window/tabs/preferences.language`;

/**
 * @param {import("@playwright/test").Page} page
 * @param {string} language
 * @returns {Promise<void>}
 */
async function chooseLanguage(page, language) {
  await page.evaluate(([id, value]) => window.qx.core.Id.getQxObject(id).setModelSelection([value]), [LANGUAGE, language]);
}

test("the language is a setting of the user", async ({ page }) => {
  const table = widget(page, `${LIST}/table`);
  await login(page, "bob");
  await expect(table).toContainText("Title");
  await choose(page, USER, "preferences");
  await expect(widget(page, LANGUAGE)).toBeVisible();
  await chooseLanguage(page, "de");
  await expect(table).toContainText("Titel");
  await page.reload();
  await expect(table).toContainText("Titel");
  await choose(page, USER, "preferences");
  const reset = widget(page, `${USER}/preferences/window/tabs/reset-preferences.language`);
  await reset.click();
  await expect(table).toContainText("Title");
  await expect(reset).toBeHidden();
});

/**
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<{sidebar: number, columns: Record<string, number>}>} widths in pixels, of the visible columns
 */
function readLayout(page) {
  return page.evaluate(list => {
    const find = id => window.qx.core.Id.getQxObject(id);
    const table = find(`${list}/table`);
    const model = table.getTableColumnModel();
    const columns = model.getVisibleColumns().map(index => [table.getTableModel().getColumnId(index), model.getColumnWidth(index)]);
    return { sidebar: find("application/sidebar").getBounds().width, columns: Object.fromEntries(columns) };
  }, LIST);
}

/**
 * Waits until the server has stored a setting.
 *
 * @param {import("@playwright/test").Page} page
 * @param {() => Promise<void>} act
 * @returns {Promise<void>}
 */
async function stored(page, act) {
  const isChange = response => response.request().method() === "PUT" && response.url().endsWith("/preferences/values");
  const [response] = await Promise.all([page.waitForResponse(isChange), act()]);
  expect(response.status()).toBe(204);
}

/**
 * @param {import("@playwright/test").Page} page
 * @param {number} x
 * @param {number} y
 * @param {number} distance to the right
 * @returns {Promise<void>}
 */
async function drag(page, x, y, distance) {
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + distance / 2, y, { steps: 5 });
  await page.mouse.move(x + distance, y, { steps: 5 });
  await page.mouse.up();
}

test("the sizes of panes and the columns stay as the user has left them", async ({ page }) => {
  await login(page, "lea");
  await expect(widget(page, `${LIST}/table`)).toContainText("Title");
  const before = await readLayout(page);

  const sidebar = await widget(page, "application/sidebar").boundingBox();
  await stored(page, () => drag(page, sidebar.x + sidebar.width + 2, sidebar.y + 400, 90));
  const moved = await readLayout(page);
  expect(Math.abs(moved.sidebar - before.sidebar - 90)).toBeLessThan(8);

  const header = await widget(page, `${LIST}/table`).getByText("Persons", { exact: true }).boundingBox();
  const table = await widget(page, `${LIST}/table`).boundingBox();
  await stored(page, () => drag(page, table.x + moved.columns.creators - 1, header.y + header.height / 2, 100));
  await stored(page, () => page.evaluate(id => {
    window.qx.core.Id.getQxObject(id).getTableColumnModel().setColumnVisible(3, false);
  }, `${LIST}/table`));
  await expect.poll(async () => Object.keys((await readLayout(page)).columns)).toEqual(["creators", "title", "year", "type"]);
  const after = await readLayout(page);
  expect(after.columns.creators).toBeGreaterThan(moved.columns.creators + 50);

  await page.reload();
  await expect(widget(page, `${LIST}/table`)).toContainText("Title");
  await expect.poll(async () => Object.keys((await readLayout(page)).columns)).toEqual(["creators", "title", "year", "type"]);
  await expect.poll(async () => Math.abs((await readLayout(page)).sidebar - after.sidebar)).toBeLessThan(3);
  await expect.poll(async () => Math.abs((await readLayout(page)).columns.creators - after.columns.creators)).toBeLessThan(5);

  // The table's own menu has an entry to return to the original widths
  await widget(page, `${LIST}/table`).evaluate((_, id) => {
    window.qx.core.Id.getQxObject(id).getChildControl("column-button").getMenu().open();
  }, `${LIST}/table`);
  await stored(page, () => page.getByText("Reset column widths").last().click());
  await expect.poll(async () => (await readLayout(page)).columns.creators).toBeLessThan(after.columns.creators - 30);

  // The next user of this browser has other sizes
  await logout(page);
  await login(page, "bob");
  await expect(widget(page, `${LIST}/table`)).toContainText("Published in");
  await expect.poll(async () => Math.abs((await readLayout(page)).sidebar - before.sidebar)).toBeLessThan(3);
});
