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

test("only administrators see which plugin adds an entry to a menu", async ({ page }) => {
  const button = "application/toolbar/references-new";
  const open = async () => {
    // The administrator has no library, so the arrow is disabled, but the menu has the entries
    await page.waitForFunction(id => window.qx.core.Id.getQxObject(id), `${button}/folders`);
    await page.evaluate(id => window.qx.core.Id.getQxObject(id).open(), `${button}/arrow`);
    const entry = widget(page, `${button}/folders`);
    await expect(entry).toBeVisible();
    const text = await entry.innerText();
    await page.keyboard.press("Escape");
    return text;
  };
  const plugin = "folders";
  await login(page, "ann");
  expect(await open()).not.toContain(plugin);
  await logout(page);
  await enterCredentials(page, "admin", PASSWORD);
  expect(await open()).toContain(plugin);
  await logout(page);
  await enterCredentials(page, "ann", PASSWORD);
  expect(await open()).not.toContain(plugin);
});

test("a narrow window shows the buttons of the toolbar without their labels", async ({ page }) => {
  await login(page, "ann");
  const features = () => page.evaluate(() => window.qx.core.Id.getQxObject("application/toolbar/library").getShowFeatures());
  const tooltip = () => page.evaluate(() => window.qx.core.Id.getQxObject("application/toolbar/library").getToolTipText()?.toString() ?? null);
  await expect(widget(page, "application/toolbar/library")).toContainText("Library");
  // Narrower than the toolbar can be, and with few plugins the labels need little space
  await page.setViewportSize({ width: 250, height: 900 });
  await expect.poll(features).toBe("icon");
  expect(await tooltip()).toBe("Library");
  await page.setViewportSize({ width: 1280, height: 900 });
  await expect.poll(features).toBe("both");
  expect(await tooltip()).toBeNull();
});

test("the labels of the toolbar do not flicker after the login", async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => {
    window.widths = new Set();
    const watch = () => {
      const button = document.querySelector('[data-qx-object-id="application/toolbar/user"]');
      if (button?.offsetWidth) {
        window.widths.add(button.offsetWidth);
      }
      requestAnimationFrame(watch);
    };
    watch();
  });
  // The administrator has the most buttons
  await enterCredentials(page, "admin", PASSWORD);
  await page.waitForFunction(() => window.qx.core.Id.getQxObject("application/toolbar/references-new/folders"));
  await page.waitForTimeout(500);
  expect(await page.evaluate(() => window.widths.size)).toBe(1);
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

test("no message about a session that has ended covers the login form", async ({ page, context }) => {
  await login(page, "bob");
  await context.clearCookies();
  // Several requests can fail before the application knows why. The first message is open then, the second one waits
  await page.evaluate(async () => {
    const application = window.qx.core.Init.getApplication();
    const alert = error => void application.getDialogs().alert(error.message);
    await Promise.all([0, 1].map(() => application.getServer().call("core.secrets").catch(alert)));
  });
  await expect(widget(page, "application/login/username")).toBeVisible();
  await expect(widget(page, "application/dialog")).toHaveCount(0);
  await widget(page, "application/login/username").click();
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
