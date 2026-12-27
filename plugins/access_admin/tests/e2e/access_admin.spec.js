import { expect, test } from "@playwright/test";
import { choose, detachWindow, enterCredentials, login, logout, PASSWORD, widget } from "../../../../tests/e2e/helpers.js";

const ADMIN = "application/toolbar/admin";
const USER = "application/toolbar/user";
const ACCESS = `${ADMIN}/access_admin-access/window`;
const LIBRARIES = `${ADMIN}/access_admin-libraries/window`;
const DIALOG = "application/dialog";

/**
 * Brings a section of the window to the front
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} name
 * @returns {Promise<void>}
 */
async function openSection(page, name) {
  await page.evaluate(id => {
    const section = window.qx.core.Id.getQxObject(id);
    section.getLayoutParent().getLayoutParent().setSelection([section]);
  }, `${ACCESS}/${name}`);
}

/**
 * Makes sure that a user finds no administration, neither in the menu "Admin" nor in the own menu
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<void>}
 */
async function expectNoAdministration(page) {
  await expect(widget(page, ADMIN)).toBeHidden();
  await widget(page, USER).click();
  await expect(widget(page, `${USER}/preferences`)).toBeVisible();
  await expect(widget(page, `${USER}/access_admin`)).toBeHidden();
  await widget(page, USER).click();
}

/**
 * Closes a window, so that it does not cover another one
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id
 * @returns {Promise<void>}
 */
async function closeWindow(page, id) {
  await page.evaluate(name => window.qx.core.Id.getQxObject(name).close(), id);
}

/**
 * Answers a question
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} text
 * @returns {Promise<void>}
 */
async function answer(page, text) {
  await widget(page, `${DIALOG}/input`).fill(text);
  await widget(page, `${DIALOG}/ok`).click();
}

test("from a new user to a shared library", async ({ page, browser }) => {
  /** @type {string[]} */
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-access");

  await openSection(page, "users");
  await widget(page, `${ACCESS}/users/add`).click();
  await answer(page, "dora");
  await expect(widget(page, `${DIALOG}/input`)).toHaveAttribute("type", "password");
  await answer(page, PASSWORD);
  await widget(page, `${ACCESS}/users/details/name`).fill("Dora");
  await widget(page, `${ACCESS}/users/details/save`).click();
  await expect(widget(page, `${ACCESS}/users/list`)).toContainText("Dora (dora)");

  await closeWindow(page, ACCESS);
  await choose(page, ADMIN, "access_admin-libraries");
  // There are several types of libraries, so the button has a menu
  await expect(widget(page, `${LIBRARIES}/libraries/add`)).toBeHidden();
  await widget(page, `${LIBRARIES}/libraries/add-menu`).click();
  await expect(widget(page, `${LIBRARIES}/libraries/add-menu/remote`)).toContainText("Simulated system");
  await widget(page, `${LIBRARIES}/libraries/add-menu/local`).click();
  await answer(page, "Döras Bücher");
  await expect(widget(page, `${DIALOG}/input`)).toHaveValue("doras-bucher");
  await widget(page, `${DIALOG}/ok`).click();
  await expect(widget(page, `${LIBRARIES}/libraries/details/name`)).toHaveValue("Döras Bücher");
  await expect(widget(page, `${LIBRARIES}/libraries/details/kind`)).toHaveText("Bibliograph");

  // Dora has nothing yet
  const dora = await (await browser.newContext()).newPage();
  await login(dora, "dora");
  await expectNoAdministration(dora);

  await closeWindow(page, LIBRARIES);
  await choose(page, ADMIN, "access_admin-access");
  await openSection(page, "projects");
  await widget(page, `${ACCESS}/projects/add`).click();
  await answer(page, "Doras Projekt");
  const details = `${ACCESS}/projects/details`;
  await widget(page, `${details}/username`).locator("input").fill("dora");
  await widget(page, `${details}/add-user`).click();
  await expect(widget(page, `${details}/role-dora`)).toBeVisible();
  await page.evaluate(id => {
    const object = window.qx.core.Id.getQxObject(id);
    object.setSelection([object.getChildren().find(item => item.getModel() === "doras-bucher")]);
  }, `${details}/library`);
  await widget(page, `${details}/add-library`).click();
  await expect(widget(page, `${details}/read-only-doras-bucher`)).toBeVisible();

  // The library appears without a reload. As a manager, she can administrate the project
  await expect(widget(dora, "application/toolbar/library")).toContainText("Döras Bücher");
  await expectNoAdministration(dora);
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).setModelSelection(["manager"]), `${details}/role-dora`);
  await choose(dora, USER, "access_admin");
  await expect(widget(dora, `${ACCESS}/projects/list`)).toContainText("Doras Projekt");
  await expect(widget(dora, `${ACCESS}/projects/add`)).toBeHidden();
  await expect(widget(dora, ADMIN)).toBeHidden();

  // Deleting the library needs its ID
  await closeWindow(page, ACCESS);
  await choose(page, ADMIN, "access_admin-libraries");
  await widget(page, `${LIBRARIES}/libraries/details/delete`).click();
  await answer(page, "wrong");
  await widget(page, `${DIALOG}/ok`).click();
  await widget(page, `${LIBRARIES}/libraries/details/delete`).click();
  await answer(page, "doras-bucher");
  await expect(widget(page, `${LIBRARIES}/libraries/list`)).not.toContainText("Döras Bücher");

  // Changing the password ends the session
  await choose(dora, USER, "preferences");
  const section = "application/toolbar/user/preferences/window/tabs/password";
  await dora.evaluate(id => {
    const tab = window.qx.core.Id.getQxObject(id).getLayoutParent();
    tab.getLayoutParent().getLayoutParent().setSelection([tab]);
  }, section);
  await widget(dora, `${section}/old`).fill(PASSWORD);
  await widget(dora, `${section}/new`).fill("another password");
  await widget(dora, `${section}/repeated`).fill("another password");
  await widget(dora, `${section}/save`).click();
  await widget(dora, `${DIALOG}/ok`).click();
  await enterCredentials(dora, "dora", "another password");
  await expect(widget(dora, "application/window")).toBeVisible();
  await dora.context().close();
  expect(errors).toEqual([]);
});

test("the administration in a browser window of its own", async ({ page }) => {
  /** @type {string[]} */
  const errors = [];
  page.context().on("weberror", error => errors.push(String(error.error())));
  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-access");
  await openSection(page, "groups");
  const popup = await detachWindow(page, ACCESS);
  await expect(popup).toHaveTitle("Users and projects");

  // Questions appear where the user is working
  await widget(popup, `${ACCESS}/groups/add`).click();
  await answer(popup, "Readers");
  await expect(widget(popup, `${ACCESS}/groups/details/name`)).toHaveValue("Readers");

  // A question that is still open returns with the content
  await widget(popup, `${ACCESS}/groups/details/delete`).click();
  await expect(widget(popup, `${DIALOG}/ok`)).toBeVisible();
  await popup.close({ runBeforeUnload: true });
  await expect(widget(page, `${ACCESS}/groups/list`)).toContainText("Readers");
  await widget(page, `${DIALOG}/ok`).click();
  await expect(widget(page, `${ACCESS}/groups/list`)).not.toContainText("Readers");

  // Logging out closes the browser window
  const again = await detachWindow(page, ACCESS);
  await Promise.all([again.waitForEvent("close"), logout(page)]);
  expect(errors).toEqual([]);
});

test("what the user is entering stays when somebody changes something else", async ({ page }) => {
  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-libraries");
  await widget(page, `${LIBRARIES}/libraries/list`).getByText("Old books").click();
  await widget(page, `${LIBRARIES}/libraries/details/name`).fill("Very old books");
  const reloaded = page.waitForResponse(response => response.url().endsWith("/library-settings"));
  await page.evaluate(() =>
    fetch("/api/v1/plugins/access_admin/groups", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "Another group" })
    })
  );
  await reloaded;
  await page.waitForFunction(
    id => window.qx.core.Id.getQxObject(id).getChildren().some(item => item.getLabel() === "Another group"),
    `${ACCESS}/groups/list`
  );
  await expect(widget(page, `${LIBRARIES}/libraries/details/name`)).toHaveValue("Very old books");
});

test("the plugin manager groups plugins by category and links their README", async ({ page }) => {
  const plugins = `${ADMIN}/access_admin-plugins/window/plugins`;
  const list = widget(page, `${plugins}/list`);
  const header = widget(page, `${plugins}/list/group-administration`);
  const entry = list.getByText("Administration", { exact: true });
  const other = list.getByText("Preferences", { exact: true });
  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-plugins");
  await expect(header).toHaveAttribute("aria-expanded", "true");
  await entry.click();
  const link = widget(page, `${plugins}/details/readme`).getByRole("link");
  await expect(link).toBeVisible();

  // The details of the selected plugin stay when its group is closed, also after the list was loaded again
  await header.click();
  await expect(entry).toBeHidden();
  await expect(other).toBeVisible();
  await expect(link).toBeVisible();
  await page.evaluate(() => {
    const manager = window.qx.core.Init.getApplication().getManager();
    return manager.call(window.bibliograph.plugins.access_admin.api.actions.reload);
  });
  await expect(header).toHaveAttribute("aria-expanded", "false");
  await expect(entry).toBeHidden();
  await expect(link).toBeVisible();

  // With the keyboard, the header opens the group, and the arrows pass over the headers
  await header.press("Enter");
  await expect(entry).toBeVisible();
  await header.press("Space");
  await expect(entry).toBeHidden();
  await header.click();
  const selected = () =>
    page.evaluate(id => window.qx.core.Id.getQxObject(id).getSelection()[0].getModel(), `${plugins}/list`);
  expect(await selected()).toBe("access_admin");
  const order = await page.evaluate(
    id => window.qx.core.Id.getQxObject(id).getSelectables().map(item => item.getModel()),
    `${plugins}/list`
  );
  await entry.click();
  await page.keyboard.press("ArrowUp");
  await expect.poll(selected).toBe(order[order.indexOf("access_admin") - 1]);
  await entry.click();

  const [readme] = await Promise.all([page.waitForEvent("popup"), link.click()]);
  await expect(readme.getByRole("heading", { level: 1 })).toHaveText("Administration");
});

test("the plugin manager shows which plugins are off, and finds plugins", async ({ page }) => {
  const plugins = `${ADMIN}/access_admin-plugins/window/plugins`;
  const list = widget(page, `${plugins}/list`);
  const search = widget(page, `${plugins}/search`);
  const header = widget(page, `${plugins}/list/group-administration`);
  const administration = list.getByText("Administration", { exact: true });
  const preferences = list.getByText(/^Preferences/);
  const color = locator => locator.evaluate(element => window.getComputedStyle(element).color);
  // Other plugins can be missing, and these two cannot be switched off
  await page.route("**/api/v1/plugins", async route => {
    const response = await route.fetch();
    const off = { enabled: false, status: "stopped" };
    const json = (await response.json()).map(plugin => (plugin.id === "preferences" ? { ...plugin, ...off } : plugin));
    await route.fulfill({ response, json });
  });
  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-plugins");
  await expect(preferences).toHaveText("Preferences –");
  expect(await color(preferences)).not.toBe(await color(administration));

  // By words of the description, in any order, also in a closed group. Headers of groups without a result are hidden, and
  // the selected plugin keeps its details
  await preferences.click();
  await header.click();
  await expect(administration).toBeHidden();
  await search.fill("PROJECTS users");
  await expect(administration).toBeVisible();
  await expect(preferences).toBeHidden();
  await expect(widget(page, `${plugins}/list/group-interface`)).toBeHidden();
  await expect(widget(page, `${plugins}/details/readme`)).toBeVisible();

  // The filter stays when the list is loaded again
  await page.evaluate(() => {
    const manager = window.qx.core.Init.getApplication().getManager();
    return manager.call(window.bibliograph.plugins.access_admin.api.actions.reload);
  });
  await expect(administration).toBeVisible();
  await expect(preferences).toBeHidden();

  // By name
  await search.fill("prefer");
  await expect(preferences).toBeVisible();
  await expect(administration).toBeHidden();

  // Without a search, the group is closed as before
  await search.press("Escape");
  await expect(search).toHaveValue("");
  await expect(preferences).toBeVisible();
  await expect(header).toHaveAttribute("aria-expanded", "false");
  await expect(administration).toBeHidden();
});

test("write a message for the login page, and reset it", async ({ page }) => {
  const form = `${ADMIN}/access_admin-general/window/details/settings`;
  const message = widget(page, `${form}/setting-login_message`);
  const notice = widget(page, "application/login/notice");
  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-general");
  await message.fill("Closed on <b>Monday</b>.\nSee https://example.org/news.");
  await widget(page, `${form}/setting-session_days`).fill("0");
  await widget(page, `${form}/save`).click();
  await expect(widget(page, DIALOG)).toContainText("from 1 to 365");
  await widget(page, `${DIALOG}/ok`).click();
  await widget(page, `${form}/setting-session_days`).fill("14");
  await widget(page, `${form}/save`).click();
  await expect(widget(page, `${form}/reset-login_message`)).toBeVisible();
  await expect(widget(page, `${form}/reset-session_days`)).toBeHidden();
  if (process.env.SHOT) await page.screenshot({ path: "/tmp/t/general.png" });
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).close(), `${ADMIN}/access_admin-general/window`);

  await logout(page);
  await expect(notice).toContainText("Closed on <b>Monday</b>.");
  await expect(notice.getByRole("link")).toHaveAttribute("href", "https://example.org/news");
  if (process.env.SHOT) await page.screenshot({ path: "/tmp/t/login.png" });

  await enterCredentials(page, "admin", PASSWORD);
  await choose(page, ADMIN, "access_admin-general");
  await widget(page, `${form}/reset-login_message`).click();
  await expect(message).toHaveValue("");
  await widget(page, `${form}/save`).click();
  await expect(widget(page, `${form}/reset-login_message`)).toBeHidden();
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).close(), `${ADMIN}/access_admin-general/window`);
  await logout(page);
  await expect(widget(page, "application/login/username")).toBeVisible();
  await expect(notice).toBeHidden();
});
