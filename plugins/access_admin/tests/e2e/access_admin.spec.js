import { expect, test } from "@playwright/test";
import { enterCredentials, login, PASSWORD, widget } from "../../../../tests/e2e/helpers.js";

const WINDOW = "application/toolbar/access_admin/window";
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
  }, `${WINDOW}/${name}`);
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
  await widget(page, "application/toolbar/access_admin").click();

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
  await expect(widget(dora, "application/toolbar/access_admin")).toBeHidden();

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
  await expect(widget(dora, "application/toolbar/references-library")).toContainText("Döras Bücher");
  await expect(widget(dora, "application/toolbar/access_admin")).toBeHidden();
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).setModelSelection(["manager"]), `${details}/role-dora`);
  await widget(dora, "application/toolbar/access_admin").click();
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
  await widget(dora, "application/toolbar/preferences").click();
  const section = "application/toolbar/preferences/window/tabs/password";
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
