import { expect, test } from "@playwright/test";
import { choose, login, openPage, switchPlugin, widget } from "../../../../tests/e2e/helpers.js";

const ADD = "application/toolbar/sample-add";
const LIST = "application/workspace/sample/list";
const DIALOG = "application/workspace/sample/note";
const COUNTER = "application/statusbar/sample-counter";

test.describe.configure({ mode: "serial" });
test.beforeEach(({ playwright, baseURL }) => switchPlugin(playwright, baseURL, "sample", true));
test.afterAll(({ playwright, baseURL }) => switchPlugin(playwright, baseURL, "sample", false));

test("the plugin and its extension work, for all users who see the library", async ({ page, browser }) => {
  /** @type {string[]} */
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));

  await login(page, "ann");
  await expect(widget(page, COUNTER)).toHaveText(/: 0$/);
  const other = await (await browser.newContext()).newPage();
  await login(other, "bob");
  await expect(widget(other, COUNTER)).toHaveText(/: 0$/);

  await openPage(page, "sample");
  await openPage(other, "sample");
  await widget(page, ADD).click();
  await widget(page, `${DIALOG}/text`).fill(" ");
  await widget(page, `${DIALOG}/save`).click();
  await expect(widget(page, `${DIALOG}/window`)).toBeVisible();
  await widget(page, `${DIALOG}/text`).fill("Hello");
  await widget(page, `${DIALOG}/save`).click();
  await expect(widget(page, `${DIALOG}/window`)).toHaveCount(0);
  for (const each of [page, other]) {
    await expect(widget(each, LIST)).toContainText("Hello (Ann)");
    await expect(widget(each, COUNTER)).toHaveText(/: 1$/);
  }

  // Bob may only read
  const enabled = await other.evaluate(id => window.qx.core.Id.getQxObject(id).getEnabled(), ADD);
  expect(enabled).toBe(false);
  await other.context().close();
  expect(errors).toEqual([]);
});

test("a missing secret is asked for, and the request is repeated", async ({ page }) => {
  await login(page, "ann");
  await widget(page, "application/toolbar/sample-sign").click();
  await widget(page, "application/dialog/input").fill("key");
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, "application/dialog/message")).toHaveText(/^[0-9a-f]{16}$/);
  await widget(page, "application/dialog/ok").click();

  // It is stored now
  await widget(page, "application/toolbar/sample-sign").click();
  await expect(widget(page, "application/dialog/message")).toHaveText(/^[0-9a-f]{16}$/);
});

test("switching off removes everything from open windows, and switching on brings it back", async ({
  page,
  playwright,
  baseURL
}) => {
  await login(page, "ann");
  await expect(widget(page, COUNTER)).toBeVisible();
  await openPage(page, "sample");
  await expect(widget(page, LIST)).toBeVisible();

  await switchPlugin(playwright, baseURL, "sample", false);
  for (const id of [ADD, LIST]) {
    await expect(widget(page, id)).toHaveCount(0);
  }
  // Without contributions, the status bar is invisible
  await expect(widget(page, "application/statusbar")).toBeHidden();
  await expect(widget(page, "application/toolbar/user-name")).toContainText("Ann");

  await switchPlugin(playwright, baseURL, "sample", true);
  await expect(widget(page, COUNTER)).toBeVisible();
  await openPage(page, "sample");
  await expect(widget(page, LIST)).toContainText("Hello (Ann)");
  await expect(widget(page, COUNTER)).toHaveText(/: 1$/);
});

test("administrators switch plugins and change their settings, users store their keys", async ({ page }) => {
  await login(page, "admin");
  await choose(page, "application/toolbar/setup", "access_admin");
  const section = "application/toolbar/setup/access_admin/window/plugins";
  await page.evaluate(id => {
    const plugins = window.qx.core.Id.getQxObject(id);
    plugins.getLayoutParent().getLayoutParent().setSelection([plugins]);
  }, section);
  await widget(page, `${section}/list`).getByText("Sample", { exact: true }).click();
  await expect(widget(page, COUNTER)).toBeVisible();
  const setting = widget(page, `${section}/details/settings/setting-longest_note`);
  await setting.fill("many");
  await widget(page, `${section}/details/settings/save`).click();
  await widget(page, "application/dialog/ok").click();
  await setting.fill("500");
  await widget(page, `${section}/details/settings/save`).click();
  await expect(setting).toHaveValue("500");
  await widget(page, `${section}/details/enabled`).click();
  await expect(widget(page, "application/statusbar")).toBeHidden();
  await expect(widget(page, `${section}/list`).getByText("Sample –", { exact: true })).toBeVisible();
  await widget(page, `${section}/details/enabled`).click();
  await expect(widget(page, COUNTER)).toBeVisible();

  await page.evaluate(() => window.qx.core.Id.getQxObject("application/toolbar/setup/access_admin/window").close());
  await choose(page, "application/toolbar/setup", "preferences");
  await page.evaluate(() => {
    const secrets = window.qx.core.Id.getQxObject("application/toolbar/setup/preferences/window/tabs/secrets");
    const tabs = window.qx.core.Id.getQxObject("application/toolbar/setup/preferences/window/tabs");
    tabs.setSelection([tabs.getChildren().find(each => each.getChildren().includes(secrets))]);
  });
  const secrets = widget(page, "application/toolbar/setup/preferences/window/tabs/secrets");
  await expect(secrets).toContainText("Not stored");
  await secrets.getByText("Change …").click();
  await widget(page, "application/dialog/input").fill("key");
  await widget(page, "application/dialog/ok").click();
  await expect(secrets).toContainText(/Stored/);
  await secrets.getByText("Change …").click();
  await widget(page, "application/dialog/choice-delete").click();
  await expect(secrets).toContainText("Not stored");
});
