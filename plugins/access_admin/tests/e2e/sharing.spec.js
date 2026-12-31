import { expect, test } from "@playwright/test";
import { choose, login, openLibrary, PASSWORD, treeNode, widget } from "../../../../tests/e2e/helpers.js";

const LIBRARY = "application/toolbar/library";
const SHARE = "application/toolbar/admin/access_admin-access/window/share";
const DIALOG = "application/dialog";
const PANELS = "application/sidebar/folders/projects";
const URL = "/api/v1/plugins/access_admin";

/**
 * Creates users and a library that belongs to the first of them
 *
 * @param {import("@playwright/test").Playwright} playwright
 * @param {string} baseURL
 * @param {string} library ID and name
 * @param {string[]} usernames
 * @returns {Promise<void>}
 */
async function prepare(playwright, baseURL, library, usernames) {
  const request = await playwright.request.newContext({ baseURL });
  const send = async (method, path, data) => expect((await request[method](path, { data })).ok()).toBe(true);
  await send("post", "/api/v1/session", { username: "admin", password: PASSWORD });
  for (const username of usernames) {
    await send("post", `${URL}/users`, { username, password: PASSWORD, name: `${username[0].toUpperCase()}${username.slice(1)} Kim` });
  }
  await send("post", `${URL}/libraries`, { id: library, name: library });
  await send("put", `${URL}/libraries/${library}/people`, { username: usernames[0], role: "owner" });
  await request.dispose();
}

/**
 * Whether the user may share the open library
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<boolean>}
 */
function canShare(page) {
  return page.evaluate(id => window.qx.core.Id.getQxObject(id).getEnabled(), `${LIBRARY}/access_admin-share`);
}

test("an owner shares a library", async ({ page, browser, playwright, baseURL }) => {
  /** @type {string[]} */
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  await prepare(playwright, baseURL, "olgas", ["olga", "paul"]);
  const paul = await (await browser.newContext()).newPage();
  await login(paul, "paul");
  await expect(widget(paul, `${PANELS}/shared`)).toHaveCount(0);

  await login(page, "olga");
  await expect(widget(page, `${PANELS}/own/toggle`)).toContainText("My libraries");
  await openLibrary(page, "olgas");
  await choose(page, LIBRARY, "access_admin-share");
  await expect(widget(page, `${SHARE}/people`)).toContainText("Olga Kim (you)");
  await widget(page, `${SHARE}/username`).fill("nobody");
  await widget(page, `${SHARE}/add`).click();
  await expect(widget(page, `${SHARE}/problem`)).toContainText("nobody");
  await widget(page, `${SHARE}/username`).fill("paul");
  await widget(page, `${SHARE}/username`).press("Enter");
  await expect(widget(page, `${SHARE}/people/role-paul`)).toContainText("View");
  await expect(widget(page, `${SHARE}/problem`)).toBeHidden();

  // The library appears without a reload, with the name of its owner
  await expect(widget(paul, `${PANELS}/shared/toggle`)).toContainText("Shared with me");
  await expect(treeNode(paul, "olgas")).toContainText("Olga Kim");
  await openLibrary(paul, "olgas");
  await widget(paul, LIBRARY).click();
  expect(await canShare(paul)).toBe(false);
  await expect(widget(paul, `${LIBRARY}/access_admin-delete`)).toBeHidden();
  await paul.keyboard.press("Escape");

  // As a manager, Paul can rename the library, and as the owner delete it
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).setModelSelection(["manager"]), `${SHARE}/people/role-paul`);
  await expect.poll(() => canShare(paul)).toBe(true);
  await choose(paul, LIBRARY, "access_admin-rename");
  await widget(paul, `${DIALOG}/input`).fill("Old maps");
  await widget(paul, `${DIALOG}/ok`).click();
  await expect(treeNode(page, "olgas")).toContainText("Old maps");
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).setModelSelection(["owner"]), `${SHARE}/people/role-paul`);
  await widget(page, `${DIALOG}/ok`).click();
  await expect(widget(page, `${SHARE}/people/owner`)).toBeVisible();
  await expect(widget(page, `${SHARE}/people/role-olga`)).toContainText("Manage");
  await expect(widget(page, `${PANELS}/shared/toggle`)).toBeVisible();
  await widget(page, `${SHARE}/close`).click();

  await expect(widget(paul, `${PANELS}/own/toggle`)).toBeVisible();
  await choose(paul, LIBRARY, "access_admin-delete");
  await widget(paul, `${DIALOG}/input`).fill("Old maps");
  await widget(paul, `${DIALOG}/ok`).click();
  await expect(treeNode(paul, "olgas")).toHaveCount(0);
  await expect(treeNode(page, "olgas")).toHaveCount(0);
  await paul.context().close();
  expect(errors).toEqual([]);
});

test("a user creates a library", async ({ page, playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  await request.post("/api/v1/session", { data: { username: "admin", password: PASSWORD } });
  const { id } = await (await request.post(`${URL}/users`, { data: { username: "rosa", password: PASSWORD, name: "Rosa" } })).json();
  await login(page, "rosa");
  await expect(widget(page, "application/sidebar/folders")).toContainText("You have no libraries yet");
  const add = widget(page, "application/sidebar/folders/new-library");
  await expect(add).toHaveCount(0);

  await request.put(`${URL}/users/${id}`, { data: { name: "Rosa", is_admin: false, is_active: true, may_create: true } });
  await request.dispose();
  await expect(widget(page, `${PANELS}/own`)).toContainText("Create one with");
  await choose(page, "application/sidebar/folders/new-library", "access_admin");
  await widget(page, `${DIALOG}/input`).fill("Rosas Notizen");
  await widget(page, `${DIALOG}/ok`).click();
  await expect(widget(page, `${PANELS}/own/tree/rosas-notizen`)).toBeVisible();
  await expect(widget(page, "application/workspace/references/list/location/library")).toContainText("Rosas Notizen");
});
