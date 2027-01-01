import { expect, test } from "@playwright/test";
import { detachWindow, login, widget } from "../../../../tests/e2e/helpers.js";

const BUTTON = "application/toolbar/end/manual";
const WINDOW = `${BUTTON}/window`;

/**
 * A part of the window
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id
 * @returns {import("@playwright/test").Locator}
 */
function part(page, id) {
  return widget(page, `${WINDOW}/${id}`);
}

/**
 * @param {import("@playwright/test").Page} page
 * @returns {import("@playwright/test").Locator} the title of the visible page
 */
function title(page) {
  return part(page, "page").locator("h1");
}

test("contents, links and history", async ({ page }) => {
  // The manual opens where the user has left it, so no other test uses this one
  await login(page, "mia");
  // The shortcut exists once the plugin runs, which is after the window appears
  await expect(widget(page, BUTTON)).toBeVisible();
  await page.keyboard.press("F1");
  await expect(title(page)).toContainText("Manual of Bibliograph");
  await expect(part(page, "version")).toContainText("development copy");
  await expect(part(page, "back")).toHaveClass(/disabled/);

  await part(page, "contents").getByText("The window", { exact: true }).click();
  await expect(title(page)).toContainText("The window");
  await part(page, "contents").getByText("Arranging the window").click();
  await expect(part(page, "page").getByRole("heading", { name: "Arranging the window" })).toBeInViewport();

  await part(page, "page").getByRole("link", { name: "Preferences" }).click();
  await expect(title(page)).toContainText("Preferences");
  await expect(part(page, "plugin")).toContainText("Preferences");
  await part(page, "back").click();
  await expect(title(page)).toContainText("The window");
  await page.keyboard.press("Alt+ArrowRight");
  await expect(title(page)).toContainText("Preferences");
  await expect(part(page, "source").locator("a")).toHaveAttribute("href", /\/blob\/main\/plugins\/preferences\/README\.md$/);
});

test("search", async ({ page }) => {
  await login(page, "ann");
  await widget(page, BUTTON).click();
  await expect(title(page)).toBeVisible();
  await part(page, "search").pressSequentially("viewer rights");
  await expect(part(page, "results")).toContainText("What you may do");
  await expect(part(page, "contents")).toBeHidden();
  await part(page, "search").press("Enter");
  await expect(title(page)).toContainText("your rights");
  await expect(part(page, "page").locator("mark").first()).toBeVisible();

  await part(page, "search").fill("xyzzy");
  await expect(part(page, "nothing")).toBeVisible();
  await part(page, "search").press("Escape");
  await expect(part(page, "contents")).toBeVisible();
  await expect(part(page, "search")).toHaveValue("");
});

test("addresses of sections, and a window of its own", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page, "ann");
  await page.evaluate(() => (window.location.hash = "#manual=user-manual/the-window.md:arranging-the-window"));
  const heading = part(page, "page").locator("[data-anchor=arranging-the-window]");
  await expect(heading).toBeInViewport();
  await expect.poll(() => page.evaluate(() => window.location.hash)).not.toContain("manual=");
  await heading.hover();
  await heading.locator("[data-copy]").click();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  expect(copied).toMatch(/\/#manual=user-manual\/the-window\.md:arranging-the-window$/);

  // The place on the page stays
  const measure = () => page.evaluate(id => window.qx.core.Id.getQxObject(id).getScrollTop(), `${WINDOW}/page`);
  const before = await measure();
  expect(before).toBeGreaterThan(0);
  const popup = await detachWindow(page, WINDOW);
  const moved = part(popup, "page");
  await expect(moved.locator("[data-anchor=arranging-the-window]")).toBeInViewport();
  await moved.getByRole("link", { name: "Preferences" }).click();
  await expect(moved.locator("h1")).toContainText("Preferences");
  await moved.locator("h1").hover();
  await moved.locator("h1 [data-copy]").click();
  expect(await popup.evaluate(() => navigator.clipboard.readText())).toMatch(/plugins\/preferences\/README\.md:preferences$/);
  await popup.close();
  await expect(title(page)).toContainText("Preferences");
});

test("the page and the size are remembered", async ({ page }) => {
  await login(page, "bob");
  await widget(page, BUTTON).click();
  await expect(title(page)).toBeVisible();
  await part(page, "contents").getByText("The window", { exact: true }).click();
  await expect(title(page)).toContainText("The window");
  const stored = page.waitForResponse(response => /"width":700\b/.test(response.request().postData() ?? ""));
  await page.evaluate(id => window.qx.core.Id.getQxObject(id).set({ width: 700, height: 500 }), WINDOW);
  await stored;
  await page.reload();
  await widget(page, BUTTON).click();
  await expect(title(page)).toContainText("The window");
  await expect.poll(() => page.evaluate(id => window.qx.core.Id.getQxObject(id).getBounds().width, WINDOW)).toBe(700);
});

test("administrators have more pages", async ({ page, browser }) => {
  await login(page, "ann");
  await widget(page, BUTTON).click();
  await expect(part(page, "contents")).toContainText("First steps");
  await expect(part(page, "contents")).not.toContainText("Installing Bibliograph");
  const other = await browser.newPage();
  await login(other, "admin");
  await widget(other, BUTTON).click();
  await expect(part(other, "contents")).toContainText("Installing Bibliograph");
  await other.close();
});
