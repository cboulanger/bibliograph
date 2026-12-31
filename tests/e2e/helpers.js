import { spawn } from "node:child_process";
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
 * Opens the menu of a button in the toolbar with its arrow, and chooses an entry.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} button object ID of the button
 * @param {string} entry object ID below that of the button
 * @returns {Promise<void>}
 */
export async function chooseAlternative(page, button, entry) {
  await openAlternatives(page, button);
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
 * Brings a tab to the front.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id object ID of the page of the tab view
 * @returns {Promise<void>}
 */
export async function openTab(page, id) {
  await page.evaluate(name => {
    const tab = window.qx.core.Id.getQxObject(name);
    tab.getLayoutParent().getLayoutParent().setSelection([tab]);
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

/**
 * Shows a page of the editor, and moves it to a browser window of its own with the button beside its name.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id of the page, for example `notes`
 * @returns {Promise<import("@playwright/test").Page>} the new browser window. Object IDs are the same there
 */
export async function detachEditorPage(page, id) {
  await widget(page, `${EDITOR}/toolbar/${id}`).click();
  const button = widget(page, `${EDITOR}/toolbar/${id}/detach`);
  const [popup] = await Promise.all([page.waitForEvent("popup"), button.click()]);
  await expect(button).toBeHidden();
  return popup;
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
export async function drag(page, source, target, beforeDrop) {
  // The table replaces its cells when it is loaded again
  const measure = async locator => {
    let box = null;
    await expect.poll(async () => (box = await locator.boundingBox())).not.toBeNull();
    return box;
  };
  const isDragging = () =>
    page.evaluate(() => {
      const { DragDrop } = window.qx.event.handler;
      return window.qx.event.Registration.getManager(document).getHandler(DragDrop).isSessionActive();
    });
  // Other tests add items to the same table. If it is loaded again just after the button is pressed, no drag starts, and if
  // that moves the rows, another item is dragged. Then try again
  await expect(async () => {
    // Measured first: if the rows move after that, the pointer may be over another one
    const before = await measure(source);
    await source.hover();
    await page.mouse.down();
    await page.mouse.move(before.x + before.width / 2 + 20, before.y + before.height / 2 + 5, { steps: 5 });
    const started = await isDragging();
    const { y } = await measure(source);
    if (!started || y !== before.y) {
      await page.keyboard.press("Escape");
      await page.mouse.up();
    }
    expect({ started, y }).toEqual({ started: true, y: before.y });
  }).toPass({ timeout: 10_000 });
  // Other tests add folders to the tree, too. From the moment the button is pressed, it does not change any more, so the
  // target is measured only now
  const to = await measure(target);
  await page.mouse.move(to.x + 10, to.y + to.height / 2, { steps: 10 });
  await beforeDrop?.();
  await page.mouse.up();
}

/**
 * Checks during a drag whether a widget is highlighted as the target, and which action the pointer shows
 *
 * @param {import("@playwright/test").Page} page
 * @param {import("@playwright/test").Locator} target
 * @param {"copy"|"move"|"alias"|null} action null if nothing can be dropped there
 * @returns {Promise<void>}
 */
export async function expectDropTarget(page, target, action) {
  await expect(target).toHaveCSS("outline-style", action ? "solid" : "none");
  await expect.poll(() => page.evaluate(() => window.qx.ui.core.DragDropCursor.getInstance().getAction())).toBe(action);
}

/**
 * Opens the menu of a button in the toolbar that has an arrow. While plugins are still loading, the menu is empty and the
 * arrow is disabled
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} button object ID
 */
export async function openAlternatives(page, button) {
  await page.waitForFunction(id => window.qx.core.Id.getQxObject(id)?.getEnabled(), `${button}/arrow`);
  await widget(page, `${button}/arrow`).click();
}

/**
 * Starts another server, for tests of a plugin that would change what all other tests see.
 *
 * @param {number} offset the number of the port above that of the usual server. Each file with tests has one of its own
 * @param {string} plugins IDs of the plugins to switch on, with commas
 * @returns {{baseURL: string, start: () => Promise<void>, stop: () => void}}
 */
export function ownServer(offset, plugins) {
  const port = Number(process.env.E2E_PORT ?? "8765") + offset;
  const baseURL = `http://127.0.0.1:${port}`;
  /** @type {import("node:child_process").ChildProcess} */
  let server;
  return {
    baseURL,
    start: async () => {
      const env = { ...process.env, PYTHONPATH: "server", BIBLIOGRAPH_ENABLED_PLUGINS: plugins };
      // A group of processes, because "uv" starts another one
      server = spawn("uv", ["run", "python", "tests/e2e/server.py", String(port)], { env, stdio: "ignore", detached: true });
      const isUp = () => fetch(`${baseURL}/api/v1/health`).then(({ ok }) => ok, () => false);
      await expect.poll(isUp, { timeout: 25_000 }).toBe(true);
    },
    stop: () => process.kill(-server.pid)
  };
}
