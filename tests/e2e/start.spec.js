import { expect, test } from "@playwright/test";
import { enterCredentials, login, PASSWORD, widget } from "./helpers.js";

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
  await expect(widget(page, "application/toolbar/user-name")).toHaveText("Ann");
  await expect(widget(page, "application/login")).toBeHidden();

  await page.reload();
  await expect(widget(page, "application/toolbar/user-name")).toHaveText("Ann");

  await widget(page, "application/toolbar/logout").click();
  await expect(widget(page, "application/login/username")).toBeVisible();
  await page.reload();
  await expect(widget(page, "application/login/username")).toBeVisible();
});

test("all documented object IDs exist", async ({ page }) => {
  await login(page, "ann");
  for (const part of ["toolbar", "toolbar/setup", "toolbar/end", "sidebar", "workspace", "statusbar"]) {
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
