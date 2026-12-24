import { expect } from "@playwright/test";

/** Password of all users, see server.py */
export const PASSWORD = "correct horse";

/**
 * Finds a widget by its object ID.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id for example `application/toolbar`
 * @returns {import("@playwright/test").Locator}
 */
export function widget(page, id) {
  return page.locator(`[data-qx-object-id="${id}"]`);
}

/**
 * Opens the application and logs in.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} username
 * @returns {Promise<void>}
 */
export async function login(page, username) {
  await page.goto("/");
  await enterCredentials(page, username, PASSWORD);
  await expect(widget(page, "application/window")).toBeVisible();
}

/**
 * Fills in the login form and submits it.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} username
 * @param {string} password
 * @returns {Promise<void>}
 */
export async function enterCredentials(page, username, password) {
  await widget(page, "application/login/username").fill(username);
  await widget(page, "application/login/password").fill(password);
  await widget(page, "application/login/submit").click();
}

/**
 * Brings a page of the workspace to the front.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id ID of the contribution, for example `sample`
 * @returns {Promise<void>}
 */
export async function openPage(page, id) {
  await page.evaluate(name => {
    const workspace = window.qx.core.Id.getQxObject("application/workspace");
    workspace.setSelection([workspace.getQxObject(name)]);
  }, id);
}

/**
 * Opens a library, and waits until it can be used. The attributes in the page follow later than the widgets, so they cannot
 * tell whether a button is enabled.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id
 * @returns {Promise<void>}
 */
export async function openLibrary(page, id) {
  await expect(widget(page, "application/window")).toBeVisible();
  await page.evaluate(async library => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.api.actions.openLibrary, library);
  }, id);
  await page.waitForFunction(() => {
    const table = window.qx.core.Id.getQxObject("application/workspace/references")?.getQxObject("table");
    return table?.getEnabled();
  });
}

/**
 * Switches a plugin on or off, as an administrator.
 *
 * @param {import("@playwright/test").Playwright} playwright
 * @param {string} baseURL
 * @param {string} plugin
 * @param {boolean} enabled
 * @returns {Promise<void>}
 */
export async function switchPlugin(playwright, baseURL, plugin, enabled) {
  const request = await playwright.request.newContext({ baseURL });
  await request.post("/api/v1/session", { data: { username: "admin", password: PASSWORD } });
  const response = await request.put(`/api/v1/plugins/${plugin}`, { data: { enabled } });
  expect(response.status()).toBe(204);
  await request.dispose();
}

/**
 * Stores items without the user interface.
 *
 * @param {import("@playwright/test").Page} page of a user who has logged in
 * @param {string} library
 * @param {Array<Record<string, unknown>>} items
 * @returns {Promise<void>}
 */
export async function addItems(page, library, items) {
  const url = `/api/v1/plugins/references/libraries/${library}/items`;
  const response = await page.request.post(url, { data: items });
  expect(response.status()).toBe(200);
  expect((await response.json()).filter(({ status }) => status !== "saved")).toEqual([]);
}

/**
 * The cell of the table of items with a text.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} text
 * @returns {import("@playwright/test").Locator}
 */
export function row(page, text) {
  return widget(page, "application/workspace/references/table").getByText(text, { exact: true });
}
