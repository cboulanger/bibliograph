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
