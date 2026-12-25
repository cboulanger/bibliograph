import { expect } from "@playwright/test";

/** The object ID of the table of items with what belongs to it */
export const LIST = "application/workspace/references/list";

/** The object ID of the editor of items */
export const EDITOR = "application/workspace/references/editor";

/** The object ID of the projects with the trees of their libraries and folders */
export const PROJECTS = "application/sidebar/folders/projects";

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
 * Finds a library, or something in it, in the trees of the projects. It is found once for each project with this library.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} library
 * @param {string} [key] key of a folder, or ID of an entry such as `trash`
 * @returns {import("@playwright/test").Locator}
 */
export function treeNode(page, library, key) {
  const path = key ? `${library}/${key}` : library;
  return page.locator(`[data-qx-object-id^="${PROJECTS}/"][data-qx-object-id$="/tree/${path}"]`);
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
 * Logs out with the menu of the user.
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<void>}
 */
export async function logout(page) {
  await choose(page, "application/toolbar/user", "logout");
}

/**
 * Opens a menu and chooses an entry.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} button object ID of the button that opens the menu
 * @param {string} entry object ID below that of the button
 * @returns {Promise<void>}
 */
export async function choose(page, button, entry) {
  await widget(page, button).click();
  await widget(page, `${button}/${entry}`).click();
}

/**
 * Chooses an entry of the menu below the table of items.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} entry object ID below that of the menu button
 * @returns {Promise<void>}
 */
export async function chooseItemAction(page, entry) {
  await choose(page, `${LIST}/toolbar/menu`, entry);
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
    const table = window.qx.core.Id.getQxObject("application/workspace/references")?.getQxObject("list/table");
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
  return widget(page, `${LIST}/table`).getByText(text, { exact: true });
}

/**
 * Moves the content of a window to a browser window of its own, with the button in its caption bar.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id object ID of the window
 * @returns {Promise<import("@playwright/test").Page>} the new browser window. Object IDs are the same there
 */
export async function detachWindow(page, id) {
  await expect(widget(page, id)).toBeVisible();
  const button = await page.evaluateHandle(
    name => window.qx.core.Id.getQxObject(name).getChildControl("detach-button").getContentElement().getDomElement(),
    id
  );
  const [popup] = await Promise.all([page.waitForEvent("popup"), button.asElement().click()]);
  await page.waitForFunction(name => window.qx.core.Id.getQxObject(name).isDetached(), id);
  return popup;
}
