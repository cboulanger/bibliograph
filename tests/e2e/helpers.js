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
