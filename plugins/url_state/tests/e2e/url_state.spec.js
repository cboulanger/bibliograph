import { expect, test } from "@playwright/test";
import { EDITOR, enterCredentials, LIST, login, logout, openLibrary, PASSWORD, row, treeNode, widget } from "../../../../tests/e2e/helpers.js";

const URL_STATE = "/api/v1/plugins/access_admin/plugin-settings/url_state";
const MESSAGE = "application/dialog/message";

/**
 * @param {import("@playwright/test").Page} page
 * @returns {Record<string, string>} the parts of the address
 */
const parts = page => Object.fromEntries(new URLSearchParams(new URL(page.url()).hash.slice(1)));

/**
 * Adds a folder with an item, and one item that is in no folder.
 *
 * @param {import("@playwright/test").Page} page of a user who has logged in
 * @param {string} library
 * @param {string} name different in each test
 * @returns {Promise<{folder: string, item: string, title: string, remove: () => Promise<void>}>}
 */
async function prepare(page, library, name) {
  const folders = `/api/v1/plugins/folders/libraries/${library}`;
  const items = `/api/v1/plugins/references/libraries/${library}`;
  const [{ key: folder }] = await (await page.request.post(`${folders}/folders`, { data: [{ name }] })).json();
  const title = `Item of ${name}`;
  const response = await page.request.post(`${items}/items`, { data: [{ type: "book", fields: { title }, folders: [folder] }] });
  const [{ key: item }] = await response.json();
  const remove = async () => {
    const { version } = await (await page.request.get(`${items}/items/${item}`)).json();
    await page.request.post(`${items}/deleted-items`, { data: { [item]: version } });
    const known = (await (await page.request.get(`${folders}/folders`)).json()).find(({ key }) => key === folder);
    await page.request.post(`${folders}/deleted-folders`, { data: { [folder]: known.version } });
  };
  return { folder, item, title, remove };
}

for (const library of ["books", "remote"]) {
  test(`a link opens the same again: ${library}`, async ({ page, browser }) => {
    await login(page, "ann");
    await openLibrary(page, library);
    const { folder, item, title, remove } = await prepare(page, library, `Linked ${library}`);
    await treeNode(page, library, folder).click();
    await row(page, title).click();
    await widget(page, `${EDITOR}/toolbar/notes`).click();
    await expect.poll(() => parts(page)).toMatchObject({ library, folder, item, page: "notes" });
    const link = page.url();

    // Bob can only read, and has to log in first
    const context = await browser.newContext();
    const other = await context.newPage();
    await other.goto(link);
    await enterCredentials(other, "bob", PASSWORD);
    await expect(widget(other, `${EDITOR}/title`)).toContainText(title);
    await expect(widget(other, `${EDITOR}/notes`)).toBeVisible();
    await expect(widget(other, `${LIST}/location`)).toContainText(`Linked ${library}`);
    await expect(row(other, title)).toBeVisible();
    await expect.poll(() => other.url()).toBe(link);

    await other.reload();
    await expect(widget(other, `${EDITOR}/title`)).toContainText(title);
    await expect(widget(other, `${EDITOR}/notes`)).toBeVisible();
    await context.close();

    // What the link does not name returns to its default
    await page.evaluate(id => (window.location.hash = `#library=${id}`), library);
    await expect(widget(page, `${EDITOR}/title`)).toHaveText("");
    await expect.poll(() => Object.keys(parts(page))).toEqual(["project", "library"]);
    await remove();
  });
}

test("searches and the trash", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await page.evaluate(() => (window.location.hash = "#library=books&list=trash&search=xyz%20%26%20abc"));
  await expect(widget(page, "application/toolbar/end/search/text")).toHaveValue("xyz & abc");
  await expect(widget(page, `${LIST}/location`)).toContainText("Trash");
  await expect.poll(() => parts(page)).toMatchObject({ list: "trash", search: "xyz & abc" });
});

test("links that cannot be opened", async ({ page }) => {
  // Bob is no member of the project with this library
  await page.goto("/#library=old&item=ABC");
  await enterCredentials(page, "bob", PASSWORD);
  await expect(widget(page, MESSAGE)).toContainText("no access");
  await page.keyboard.press("Enter");
  expect(parts(page)).toEqual({ library: "old", item: "ABC" });

  // The address stays, so somebody else can log in and see it
  await logout(page);
  await enterCredentials(page, "ann", PASSWORD);
  await expect(widget(page, `${LIST}/location/library`)).toContainText("Old books");
  await expect.poll(() => parts(page).library).toBe("old");

  await page.evaluate(() => (window.location.hash = "#library=books&folder=NOTTHERE"));
  await expect(widget(page, MESSAGE)).toContainText("does not exist any more");
  await page.keyboard.press("Enter");
  await expect(widget(page, `${LIST}/location/library`)).toHaveText("Books");
});

test("the address of one user is not followed for another one", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "old");
  await expect.poll(() => parts(page).library).toBe("old");
  await logout(page);
  await enterCredentials(page, "bob", PASSWORD);
  await expect.poll(() => parts(page).library).not.toBe("old");
  await expect(widget(page, MESSAGE)).toBeHidden();
});

test("administrators choose the parts", async ({ page, playwright, baseURL }) => {
  await login(page, "mia");
  await expect.poll(() => Object.keys(parts(page))).toEqual(["project", "library"]);
  const admin = await playwright.request.newContext({ baseURL });
  await admin.post("/api/v1/session", { data: { username: "admin", password: PASSWORD } });
  try {
    const data = { parts: { own: [], enabled: { project: false }, order: [] } };
    expect((await admin.put(URL_STATE, { data })).status()).toBe(204);
    await expect.poll(() => Object.keys(parts(page))).toEqual(["library"]);
  } finally {
    await admin.put(URL_STATE, { data: { parts: null } });
  }
  await expect.poll(() => Object.keys(parts(page))).toEqual(["project", "library"]);
  await admin.dispose();
});

test("other links still work", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await expect.poll(() => parts(page).library).toBe("books");
  await page.evaluate(() => (window.location.hash = "#manual=user-manual/the-window.md"));
  await expect(widget(page, "application/toolbar/end/manual/window")).toBeVisible();
  await expect.poll(() => Object.keys(parts(page))).toEqual(["project", "library"]);
});
