import { expect, test } from "@playwright/test";
import { addItems, choose, detachEditorPage, EDITOR, LIST, login, openAlternatives, openLibrary, row, treeNode, widget } from "../../../../tests/e2e/helpers.js";

const TITLE = `${EDITOR}/main/field-title`;
const DATE = `${EDITOR}/main/field-date`;

/**
 * Messages of the browser that are no errors of the application: qooxdoo listens to "unload", and asking for an
 * item that somebody else has just deleted is answered with 404
 */
const EXPECTED = ["Permissions policy violation: unload", "Failed to load resource: the server responded with a status of 404"];

/** @type {string[]} */
let errors;

/**
 * Logs in and opens a library
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} user
 * @param {string} library
 * @returns {Promise<void>}
 */
async function open(page, user, library) {
  page.on("pageerror", error => errors.push(String(error)));
  page.on("console", message => {
    if (message.type() === "error" && !EXPECTED.some(start => message.text().startsWith(start))) {
      errors.push(message.text());
    }
  });
  await login(page, user);
  await openLibrary(page, library);
}

/**
 * Creates a book with the usual clicks
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} title
 * @returns {Promise<void>}
 */
async function addBook(page, title) {
  await choose(page, `${LIST}/toolbar/add`, "book");
  await expect(widget(page, TITLE)).toHaveValue("");
  await enter(page, TITLE, title);
  await expect(row(page, title)).toBeVisible();
}

/**
 * Selects an item in the table. Other tests add items to the same library, so the row can move away before the click
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} title
 * @returns {Promise<void>}
 */
async function select(page, title) {
  await expect(async () => {
    await row(page, title).click();
    await expect(widget(page, TITLE)).toHaveValue(title, { timeout: 2000 });
  }).toPass({ timeout: 15000 });
}

/**
 * Fills in a field and leaves it, which saves the change
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id
 * @param {string} text
 * @returns {Promise<void>}
 */
async function enter(page, id, text) {
  await widget(page, id).fill(text);
  await widget(page, id).press("Tab");
}

test.beforeEach(() => {
  errors = [];
});

/**
 * Deletes the selected item. Without the plugin `trash`, this needs a confirmation
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<void>}
 */
async function deleteSelected(page) {
  await widget(page, `${LIST}/toolbar/delete`).click();
  const confirm = widget(page, "application/dialog/ok");
  const trash = page.locator('[data-qx-object-id$="/trash"]');
  if (!(await trash.count())) {
    await confirm.click();
  }
}

for (const library of ["books", "remote"]) {
  test.describe(library, () => {
    test("create, change and delete an item", async ({ page }) => {
      await open(page, "ann", library);
      // The table creates only visible rows. In the whole library, items of other tests can push this one out of sight
      const url = `/api/v1/plugins/folders/libraries/${library}/folders`;
      const [{ key: folder }] = await (await page.request.post(url, { data: [{ name: "Create, change and delete" }] })).json();
      await treeNode(page, library, folder).click();
      await addBook(page, "First title");
      await widget(page, `${EDITOR}/main/creators/add-person`).click();
      await enter(page, `${EDITOR}/main/creators/family-0`, "Smith");
      await enter(page, `${EDITOR}/main/creators/given-0`, "Jane");
      await enter(page, DATE, "May 1961");
      await expect(row(page, "Smith, Jane")).toBeVisible();
      await expect(row(page, "1961")).toBeVisible();

      await page.reload();
      await openLibrary(page, library);
      await treeNode(page, library, folder).click();
      await select(page, "First title");
      await expect(widget(page, `${EDITOR}/main/creators/given-0`)).toHaveValue("Jane");
      await expect(widget(page, DATE)).toHaveValue("May 1961");

      await deleteSelected(page);
      await expect(row(page, "First title")).toHaveCount(0);
      await expect(widget(page, TITLE)).toBeHidden();
      expect(errors).toEqual([]);
    });

    test("two users edit the same item", async ({ page, browser }) => {
      await open(page, "ann", library);
      const carl = await (await browser.newContext()).newPage();
      await open(carl, "carl", library);
      await addBook(page, "Shared");
      await select(carl, "Shared");

      // Changes of others appear in the open form
      await enter(carl, DATE, "2001");
      await expect(widget(page, DATE)).toHaveValue("2001");

      // Both are changing the title. The text that Carl is typing stays
      await widget(carl, TITLE).fill("Carl's title");
      await enter(page, TITLE, "Ann's title");
      await enter(page, `${EDITOR}/main/field-place`.replace("place", library === "books" ? "place" : "remoteField"), "x");
      await expect(row(carl, "Ann's title")).toBeVisible();
      await expect(widget(carl, TITLE)).toHaveValue("Carl's title");
      await widget(carl, TITLE).press("Tab");
      await expect(widget(carl, "application/dialog/message")).toContainText("Ann's title");
      await widget(carl, "application/dialog/choice-theirs").click();
      await expect(widget(carl, TITLE)).toHaveValue("Ann's title");
      // A moment after it has gone, the dialog gives the focus back. The field would lose it then, and save the text
      await expect(carl.locator(":focus")).toHaveAttribute("data-qx-object-id", new RegExp(`^${EDITOR}`));

      await widget(carl, TITLE).fill("Carl's title");
      await enter(page, TITLE, "Ann's second title");
      await expect(row(carl, "Ann's second title")).toBeVisible();
      await widget(carl, TITLE).press("Tab");
      await widget(carl, "application/dialog/choice-mine").click();
      for (const each of [page, carl]) {
        await expect(widget(each, TITLE)).toHaveValue("Carl's title");
        await expect(row(each, "Carl's title")).toBeVisible();
      }

      await deleteSelected(carl);
      await expect(widget(page, TITLE)).toBeHidden();
      await carl.context().close();
      expect(errors).toEqual([]);
    });
  });
}

test("another library is opened in the tree", async ({ page }) => {
  await open(page, "ann", "books");
  await expect(widget(page, "application/workspace/references/list/location/library")).toContainText("Books");
  await treeNode(page, "remote").click();
  await expect(widget(page, "application/workspace/references/list/location/library")).toContainText("Remote books");
  await expect(widget(page, `${LIST}/location/library`)).toHaveText("Remote books");
});

test("a change in the other system conflicts with ours", async ({ page }) => {
  await open(page, "ann", "remote");
  await addBook(page, "Before");
  const url = "/api/v1/plugins/simulated_remote/libraries/remote/items";
  const items = await (await page.request.get(url)).json();
  const item = items.find(({ content }) => content.fields.title === "Before");
  const content = { ...item.content, fields: { title: "Changed there", date: "1950" } };
  expect((await page.request.post(`${url}/${item.key}`, { data: content })).status()).toBe(204);

  await enter(page, TITLE, "Changed here");
  await expect(widget(page, "application/dialog/message")).toContainText("Changed there");
  await widget(page, "application/dialog/choice-mine").click();
  await expect(widget(page, DATE)).toHaveValue("1950");
  await expect(row(page, "Changed here")).toBeVisible();
});

test("the type can be changed, and text stays if it cannot be saved", async ({ page }) => {
  await open(page, "ann", "remote");
  await addBook(page, "Convert me");
  await enter(page, `${EDITOR}/main/field-publisher`, "Reclam");
  await widget(page, `${EDITOR}/main/type`).click();
  await page.getByText("Article", { exact: true }).last().click();
  await expect(widget(page, "application/dialog/message")).toContainText("Publisher");
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${EDITOR}/main/field-publicationTitle`)).toBeVisible();
  await expect(widget(page, TITLE)).toHaveValue("Convert me");

  await enter(page, TITLE, "refuse this");
  await expect(widget(page, `${EDITOR}/message`)).toContainText("Not this title");
  await expect(widget(page, TITLE)).toHaveValue("refuse this");
  await enter(page, TITLE, "Accept this");
  await expect(row(page, "Accept this")).toBeVisible();
  await expect(widget(page, `${EDITOR}/message`)).toBeHidden();
});

test("who has created and changed an item", async ({ page, browser }) => {
  await open(page, "ann", "books");
  await addBook(page, "Edited by two");
  await widget(page, `${EDITOR}/toolbar/about`).click();
  const text = widget(page, `${EDITOR}/people/text`);
  await expect(text).toContainText(/^Created by Ann.* on .* · Last changed by Ann/);
  await expect(widget(page, `${EDITOR}/people/all`)).toBeHidden();

  const other = await (await browser.newContext()).newPage();
  await open(other, "mia", "books");
  await select(other, "Edited by two");
  await enter(other, DATE, "1999");
  await expect(text).toContainText(/Last changed by Mia/);
  await widget(page, `${EDITOR}/people/all`).click();
  await expect(widget(page, `${EDITOR}/people/list`)).toContainText(/^Mia.*Ann/);
  await other.context().close();
});

test("viewers cannot change anything", async ({ page }) => {
  await open(page, "ann", "books");
  await addBook(page, "Read only");
  // The page would go on loading what other tests change, and fail without the cookies
  await page.goto("about:blank");
  await page.context().clearCookies();
  await open(page, "bob", "books");
  await row(page, "Read only").click();
  // A page to read replaces the form
  await expect(widget(page, `${EDITOR}/main/reader/title`)).toHaveText("Read only");
  await expect(widget(page, TITLE)).toHaveCount(0);
  await expect(widget(page, `${EDITOR}/toolbar/about`)).toBeHidden();
  await expect(widget(page, `${EDITOR}/people/text`)).toContainText("Created by Ann");
  const enabled = await page.evaluate(
    ids => ids.map(id => window.qx.core.Id.getQxObject(id).getEnabled()),
    [`${LIST}/toolbar/add`, `${LIST}/toolbar/delete`, "application/sidebar/folders/toolbar/add"]
  );
  expect(enabled).toEqual([false, false, false]);
});

const NOTES = `${EDITOR}/notes`;
const ATTACHMENTS = `${EDITOR}/attachments`;

for (const library of ["books", "remote"]) {
  test(`list of notes in ${library}`, async ({ page, browser }) => {
    await open(page, "ann", library);
    await addBook(page, "With a note");
    await expect(widget(page, `${EDITOR}/toolbar/notes`)).toHaveText("Notes");
    await widget(page, `${EDITOR}/toolbar/notes`).click();
    await expect(widget(page, `${NOTES}/viewer/message`)).toHaveText("This item has no notes.");
    await widget(page, `${NOTES}/toolbar/add`).click();
    await expect(widget(page, `${NOTES}/list/item-0`)).toContainText("Empty note");
    await expect(widget(page, `${EDITOR}/toolbar/notes`)).toContainText("Notes (1)");

    // Somebody else sees it, and adds another one
    const other = await (await browser.newContext()).newPage();
    await open(other, "carl", library);
    await row(other, "With a note").click();
    await widget(other, `${EDITOR}/toolbar/notes`).click();
    await expect(widget(other, `${NOTES}/list/item-0`)).toBeVisible();
    await widget(other, `${NOTES}/toolbar/add`).click();
    await expect(widget(page, `${NOTES}/list/item-1`)).toBeVisible();

    // Empty ones are deleted without a question. The new one is selected
    await widget(other, `${NOTES}/toolbar/delete`).click();
    await expect(widget(page, `${NOTES}/list/item-1`)).toHaveCount(0);
    await expect(widget(other, `${NOTES}/viewer/message`)).toHaveText("Select a note to see it here.");
    await expect(widget(other, `${EDITOR}/toolbar/notes`)).toContainText("Notes (1)");
    await other.context().close();
  });
}

test("notes and attachments of an item", async ({ page }) => {
  await open(page, "ann", "books");
  await addItems(page, "books", [
    { key: "FORMATTED", type: "book", fields: { title: "From Zotero" } },
    { type: "note", parent: "FORMATTED", fields: { note: "<h1>An <b>important</b> note<img src=x onerror=alert(1)></h1><p>More</p>" } },
    { type: "attachment", parent: "FORMATTED", fields: { title: "Full <text>", url: "https://example.org/a.pdf" } },
    { type: "attachment", parent: "FORMATTED", fields: { title: "Bad", url: "javascript:alert(1)" } },
    { type: "book", fields: { title: "Without notes" } }
  ]);
  await row(page, "From Zotero").click();
  await expect(widget(page, `${EDITOR}/toolbar/notes`)).toContainText("Notes (1)");
  await widget(page, `${EDITOR}/toolbar/notes`).click();
  await expect(widget(page, `${NOTES}/list/item-0`)).toContainText("An important note");

  await widget(page, `${EDITOR}/toolbar/attachments`).click();
  const link = widget(page, `${ATTACHMENTS}/viewer/toolbar/link`);
  await widget(page, `${ATTACHMENTS}/list/item-0`).click();
  await expect(link.locator("a")).toHaveAttribute("href", "https://example.org/a.pdf");
  await expect(link).toHaveText("Full <text>");
  await expect(widget(page, `${ATTACHMENTS}/viewer/message`)).toHaveText("This attachment has no file here, only a link.");
  await widget(page, `${ATTACHMENTS}/list/item-1`).click();
  await expect(link).toHaveText("Bad");
  await expect(link.locator("a")).toHaveCount(0);

  // A window stays open when another item is selected, and is closed with its attachment
  const [popup] = await Promise.all([page.waitForEvent("popup"), widget(page, `${ATTACHMENTS}/viewer/toolbar/detach`).click()]);
  await expect(popup).toHaveTitle("Bad");
  await expect(widget(page, `${ATTACHMENTS}/viewer/message`)).toHaveText("Select an attachment to see it here.");
  await row(page, "Without notes").click();
  await expect(widget(page, `${EDITOR}/toolbar/attachments`)).not.toContainText("(");
  await expect(popup.locator('[data-qx-object-id$="/viewer/toolbar/link"]')).toHaveText("Bad");
  const url = "/api/v1/plugins/references/libraries/books";
  const { version } = await (await page.request.get(`${url}/items/FORMATTED`)).json();
  const closed = popup.waitForEvent("close");
  await page.request.post(`${url}/deleted-items`, { data: { FORMATTED: version } });
  await closed;
});

for (const library of ["books", "remote"]) {
  test(`files are attached and opened in the library ${library}`, async ({ page }) => {
    await open(page, "ann", library);
    await addBook(page, "With a file");
    await widget(page, `${EDITOR}/toolbar/attachments`).click();
    const chooser = page.waitForEvent("filechooser");
    await widget(page, `${ATTACHMENTS}/toolbar/add`).click();
    await (await chooser).setFiles({ name: "data.bin", mimeType: "application/octet-stream", buffer: Buffer.from("content") });
    await expect(widget(page, `${ATTACHMENTS}/list/item-0`)).toContainText("data.bin");
    // It is selected at once
    const link = widget(page, `${ATTACHMENTS}/viewer/toolbar/link`).locator("a");
    await expect(link).toHaveText("data.bin");
    await expect(widget(page, `${ATTACHMENTS}/viewer/message`)).toContainText("This kind of file cannot be shown here.");
    expect(await (await page.request.get(await link.getAttribute("href"))).text()).toBe("content");
  });
}

test("a right click on items opens their menu", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const titles = ["Menu one", "Menu two", "Menu three"];
  const response = await page.request.post("/api/v1/plugins/folders/libraries/books/folders", { data: [{ name: "Items with menu" }] });
  const [{ key: folder }] = await response.json();
  await addItems(page, "books", titles.map(title => ({ type: "book", fields: { title }, folders: [folder] })));
  await treeNode(page, "books", folder).click();
  const [one, two, three] = titles.map(title => row(page, title));
  const selected = () => page.evaluate(() => {
    const { selection } = window.bibliograph.plugins.references.api.state;
    return window.qx.core.Init.getApplication().getManager().store.get(selection).length;
  });
  const remove = widget(page, `${LIST}/toolbar/menu/folders-remove-items`);

  // The selection stays if the item belongs to it
  await one.click();
  await two.click({ modifiers: ["ControlOrMeta"] });
  await expect.poll(selected).toBe(2);
  await two.click({ button: "right" });
  await expect(remove).toBeVisible();
  expect(await selected()).toBe(2);
  await page.keyboard.press("Escape");
  await expect(remove).toBeHidden();

  // Otherwise, the item becomes the selection
  await three.click({ button: "right" });
  await expect.poll(selected).toBe(1);
  await remove.click();
  await expect(three).toHaveCount(0);
  await expect(one).toBeVisible();

  // The menu also opens below the items
  const box = await widget(page, `${LIST}/table`).boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height - 30, { button: "right" });
  await expect(remove).toBeVisible();
});

test("tags are badges that can be added and deleted", async ({ page }) => {
  const TAGS = `${EDITOR}/about/tags`;
  const LONG = "A tag that is much longer than the column, so that it has to be cut off somewhere before its end";
  await open(page, "ann", "books");
  await addItems(page, "books", [
    { type: "book", fields: { title: "Tagged" }, tags: ["law", "Weber, Max", LONG] },
    { type: "book", fields: { title: "Without tags" } }
  ]);
  await select(page, "Tagged");
  await widget(page, `${EDITOR}/toolbar/about`).click();
  await expect(widget(page, `${TAGS}/tag-0`)).toContainText("law");
  await expect(widget(page, `${TAGS}/tag-1`)).toContainText("Weber, Max");
  const [field, long] = await Promise.all([`${TAGS}/add`, `${TAGS}/tag-2`].map(id => widget(page, id).boundingBox()));
  expect(long.width).toBeLessThanOrEqual(field.width);

  // Enter keeps the focus in the field, for the next tag
  await widget(page, `${TAGS}/add`).fill(" history ");
  await widget(page, `${TAGS}/add`).press("Enter");
  await expect(widget(page, `${TAGS}/tag-3`)).toContainText("history");
  await expect(widget(page, `${TAGS}/add`)).toHaveValue("");
  await expect(widget(page, `${TAGS}/add`)).toBeFocused();
  // A tag that the item has already is not added again
  await enter(page, `${TAGS}/add`, "law");
  await expect(widget(page, `${TAGS}/add`)).toHaveValue("");
  await expect(widget(page, `${TAGS}/tag-4`)).toHaveCount(0);
  await widget(page, `${TAGS}/tag-1/remove`).click();
  await expect(widget(page, `${TAGS}/tag-1`)).toContainText("A tag that");
  await expect(widget(page, `${TAGS}/tag-3`)).toHaveCount(0);

  // Selecting another item adds what is in the field to the item that was open
  const saved = page.waitForResponse(response => (response.request().postData() ?? "").includes('"left"'));
  await widget(page, `${TAGS}/add`).fill("left");
  await row(page, "Without tags").click();
  await expect(widget(page, TITLE)).toHaveValue("Without tags");
  await expect(widget(page, `${TAGS}/tag-0`)).toBeHidden();
  await expect(widget(page, `${TAGS}/add`)).toHaveValue("");

  // Viewers see what was saved
  await saved;
  // The page would go on loading what other tests change, and fail without the cookies
  await page.goto("about:blank");
  await page.context().clearCookies();
  await open(page, "bob", "books");
  await row(page, "Tagged").click();
  const shown = `${EDITOR}/main/reader/tags`;
  for (const [index, tag] of ["law", LONG, "history", "left"].entries()) {
    await expect(widget(page, `${shown}/tag-${index}`)).toContainText(tag);
  }
  await expect(widget(page, `${shown}/tag-0/remove`)).toHaveCount(0);
  await expect(widget(page, `${shown}/add`)).toBeHidden();
  expect(errors).toEqual([]);
});

test("create items with the button in the toolbar, which remembers the type", async ({ page }) => {
  const button = "application/toolbar/references-new";
  const ITEMS = "/api/v1/plugins/references/libraries/books/items";
  // Another user, because the types are remembered
  await login(page, "carl");
  await openLibrary(page, "books");
  await openAlternatives(page, button);
  await widget(page, `${button}/references-types`).click();
  await widget(page, `${button}/references-types/report`).click();
  await expect(widget(page, TITLE)).toHaveValue("");
  await expect(widget(page, `${EDITOR}/title`)).toBeVisible();
  const tooltip = () => page.evaluate(id => window.qx.core.Id.getQxObject(id).getToolTipText(), `${button}/button`);
  await expect.poll(tooltip).toBe("New: Report");
  const types = () => page.evaluate(() => {
    const { state } = window.bibliograph.plugins.references.api;
    return window.qx.core.Init.getApplication().getManager().store.get(state.item);
  });
  const { key } = await types();
  await widget(page, `${button}/button`).click();
  await expect.poll(async () => (await types())?.key ?? key).not.toBe(key);
  expect((await types()).type).toBe("report");
  // Items without names are at the top of the table, where they would hide those of other tests
  for (const created of [key, (await types()).key]) {
    const item = await (await page.request.get(`${ITEMS}/${created}`)).json();
    expect((await page.request.post("/api/v1/plugins/references/libraries/books/deleted-items", { data: { [created]: item.version } })).status()).toBe(200);
  }
});

test("move pages of the editor to browser windows", async ({ page }) => {
  await open(page, "ann", "books");
  await addItems(page, "books", [
    { type: "book", fields: { title: "In a window", date: "1990" }, tags: ["first"] },
    { type: "book", fields: { title: "In a window too" }, tags: ["second"] }
  ]);
  await select(page, "In a window");
  const button = id => widget(page, `${EDITOR}/toolbar/${id}`);
  await expect(widget(page, `${EDITOR}/toolbar/about/detach`)).toBeHidden();

  // The page before takes the place of the one that has moved
  await button("about").click();
  const main = await detachEditorPage(page, "main");
  await expect(main).toHaveTitle(/^Main – .*In a window$/);
  await expect(widget(main, TITLE)).toHaveValue("In a window");
  await expect(widget(page, TITLE)).toHaveCount(0);
  await expect(widget(page, `${EDITOR}/about/tags`)).toContainText("first");

  // A click on its button does not take it back
  await button("main").click();
  await expect(widget(page, `${EDITOR}/about/tags`)).toBeVisible();
  await expect(widget(main, TITLE)).toBeVisible();

  // The window follows the selection, and changes are saved
  await row(page, "In a window too").click();
  await expect(widget(main, TITLE)).toHaveValue("In a window too");
  await expect(widget(page, `${EDITOR}/about/tags`)).toContainText("second");
  await expect(main).toHaveTitle(/In a window too$/);
  await enter(main, DATE, "1991");
  await expect(row(page, "1991")).toBeVisible();

  // Several windows, until nothing is left
  const others = [];
  for (const id of await page.evaluate(id => window.qx.core.Id.getQxObject(id).getChildren().filter(child => child.isVisible()).map(child => child.getModel()), `${EDITOR}/toolbar`)) {
    if (id !== "main") {
      others.push(await detachEditorPage(page, id));
    }
  }
  await expect(widget(page, `${EDITOR}/elsewhere`)).toBeVisible();
  await others.pop().close();
  await expect(widget(page, `${EDITOR}/elsewhere`)).toBeHidden();
  await Promise.all(others.map(other => other.close()));

  // Closing brings the page back, and keeps what the user is just entering
  await widget(main, DATE).fill("1992");
  await main.close();
  await expect(widget(page, DATE)).toHaveValue("1992");
  await expect(widget(page, `${EDITOR}/toolbar/main/detach`)).toBeVisible();
  await expect(row(page, "1992")).toBeVisible();

  // Without an item, the window tells why it is empty
  const again = await detachEditorPage(page, "about");
  await openLibrary(page, "remote");
  await expect(widget(again, `${EDITOR}/window-about/message`)).toBeVisible();
  await expect(widget(again, `${EDITOR}/about`)).toBeHidden();
  expect(errors).toEqual([]);
  const closed = again.waitForEvent("close");
  await choose(page, "application/toolbar/user", "logout");
  await closed;
  // Requests of the library that was just opened can still be on their way, and are then refused
  expect(errors.filter(error => !error.includes("status of 401"))).toEqual([]);
});
