import { expect, test } from "@playwright/test";
import { choose, detachWindow, enterCredentials, login, PASSWORD, widget } from "../../../../tests/e2e/helpers.js";

const WINDOW = "application/toolbar/setup/access_admin/window";
const DIALOG = "application/dialog";
const SETUP = "application/toolbar/setup";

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
  }, `${WINDOW}/${name}`);
}

/**
 * Makes sure that the menu "Setup" does not offer the administration
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<void>}
 */
async function expectNoAdministration(page) {
  await widget(page, SETUP).click();
  await expect(widget(page, `${SETUP}/preferences`)).toBeVisible();
  await expect(widget(page, `${SETUP}/access_admin`)).toBeHidden();
  await widget(page, SETUP).click();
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
  await choose(page, SETUP, "access_admin");

  await openSection(page, "users");
  await widget(page, `${WINDOW}/users/add`).click();
  await answer(page, "dora");
  await expect(widget(page, `${DIALOG}/input`)).toHaveAttribute("type", "password");
  await answer(page, PASSWORD);
  await widget(page, `${WINDOW}/users/details/name`).fill("Dora");
  await widget(page, `${WINDOW}/users/details/save`).click();
  await expect(widget(page, `${WINDOW}/users/list`)).toContainText("Dora (dora)");

  await openSection(page, "libraries");
  await widget(page, `${WINDOW}/libraries/add`).click();
  await answer(page, "Döras Bücher");
  await expect(widget(page, `${DIALOG}/input`)).toHaveValue("doras-bucher");
  await widget(page, `${DIALOG}/ok`).click();
  await widget(page, `${DIALOG}/choice-local`).click();
  await expect(widget(page, `${WINDOW}/libraries/details/name`)).toHaveValue("Döras Bücher");

  // Dora has nothing yet
  const dora = await (await browser.newContext()).newPage();
  await login(dora, "dora");
  await expectNoAdministration(dora);

  await openSection(page, "projects");
  await widget(page, `${WINDOW}/projects/add`).click();
  await answer(page, "Doras Projekt");
  const details = `${WINDOW}/projects/details`;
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
  await expect(widget(dora, "application/toolbar/library-name")).toContainText("Döras Bücher");
  await expectNoAdministration(dora);
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).setModelSelection(["manager"]), `${details}/role-dora`);
  await choose(dora, SETUP, "access_admin");
  await expect(widget(dora, `${WINDOW}/projects/list`)).toContainText("Doras Projekt");
  await expect(widget(dora, `${WINDOW}/projects/add`)).toBeHidden();

  // Deleting the library needs its ID
  await openSection(page, "libraries");
  await widget(page, `${WINDOW}/libraries/details/delete`).click();
  await answer(page, "wrong");
  await widget(page, `${DIALOG}/ok`).click();
  await widget(page, `${WINDOW}/libraries/details/delete`).click();
  await answer(page, "doras-bucher");
  await expect(widget(page, `${WINDOW}/libraries/list`)).not.toContainText("Döras Bücher");

  // Changing the password ends the session
  await choose(dora, SETUP, "preferences");
  const section = "application/toolbar/setup/preferences/window/tabs/password";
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
  await choose(page, SETUP, "access_admin");
  await openSection(page, "groups");
  const popup = await detachWindow(page, WINDOW);
  await expect(popup).toHaveTitle("Administration");

  // Questions appear where the user is working
  await widget(popup, `${WINDOW}/groups/add`).click();
  await answer(popup, "Readers");
  await expect(widget(popup, `${WINDOW}/groups/details/name`)).toHaveValue("Readers");

  // A question that is still open returns with the content
  await widget(popup, `${WINDOW}/groups/details/delete`).click();
  await expect(widget(popup, `${DIALOG}/ok`)).toBeVisible();
  await popup.close({ runBeforeUnload: true });
  await expect(widget(page, `${WINDOW}/groups/list`)).toContainText("Readers");
  await widget(page, `${DIALOG}/ok`).click();
  await expect(widget(page, `${WINDOW}/groups/list`)).not.toContainText("Readers");

  // Logging out closes the browser window
  const again = await detachWindow(page, WINDOW);
  await Promise.all([again.waitForEvent("close"), widget(page, "application/toolbar/logout").click()]);
  expect(errors).toEqual([]);
});
