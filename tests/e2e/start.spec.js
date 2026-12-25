import { expect, test } from "@playwright/test";
import { enterCredentials, login, logout, PASSWORD, widget } from "./helpers.js";

/** @type {string[]} */
let errors;

test.beforeEach(({ page }) => {
  errors = [];
  page.on("pageerror", error => errors.push(String(error)));
});

test.afterEach(() => expect(errors).toEqual([]));

test("log in and out", async ({ page }) => {
  await page.goto("/");
  await enterCredentials(page, "ann", "wrong password");
  await expect(widget(page, "application/login/message")).toBeVisible();
  await expect(widget(page, "application/window")).toBeHidden();

  await enterCredentials(page, "ann", PASSWORD);
  await expect(widget(page, "application/toolbar/user")).toContainText("Ann");
  await expect(widget(page, "application/login")).toBeHidden();

  await page.reload();
  await expect(widget(page, "application/toolbar/user")).toContainText("Ann");

  await logout(page);
  await expect(widget(page, "application/login/username")).toBeVisible();
  await page.reload();
  await expect(widget(page, "application/login/username")).toBeVisible();
});

test("only administrators have the menu Admin, with a heading for each section", async ({ page }) => {
  await login(page, "ann");
  await widget(page, "application/toolbar/user").click();
  await expect(widget(page, "application/toolbar/user/logout")).toBeVisible();
  await expect(widget(page, "application/toolbar/admin")).toBeHidden();
  await page.keyboard.press("Escape");
  await logout(page);

  await enterCredentials(page, "admin", PASSWORD);
  await widget(page, "application/toolbar/admin").click();
  for (const heading of ["Users and access", "System", "Data"]) {
    await expect(page.getByText(heading, { exact: true })).toBeVisible();
  }
});

test("all documented object IDs exist", async ({ page }) => {
  await login(page, "ann");
  for (const part of ["toolbar", "toolbar/user", "toolbar/user/logout", "toolbar/admin", "toolbar/library", "toolbar/end", "sidebar", "workspace", "statusbar"]) {
    const found = await page.evaluate(id => Boolean(window.qx.core.Id.getQxObject(id)), `application/${part}`);
    expect(found, part).toBe(true);
  }
});

test("a session that has ended leads back to the login form", async ({ page, context }) => {
  await login(page, "bob");
  await context.clearCookies();
  await page.evaluate(() => window.qx.core.Init.getApplication().getServer().call("core.secrets").catch(() => {}));
  await expect(widget(page, "application/login/username")).toBeVisible();
});

test("the colors follow the system", async ({ page }) => {
  const background = () => page.evaluate(() => getComputedStyle(window.qx.core.Init.getApplication().getRoot().getContentElement().getDomElement()).backgroundColor);
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  await expect(widget(page, "application/login")).toBeVisible();
  const dark = await background();
  await page.emulateMedia({ colorScheme: "light" });
  await expect.poll(background).not.toBe(dark);
  await page.emulateMedia({ colorScheme: "dark" });
  await expect.poll(background).toBe(dark);
});
