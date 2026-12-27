import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const ATTACHMENTS = `${EDITOR}/attachments`;
const VIEW = `${ATTACHMENTS}/viewer/text_editor`;
const TEXT = `${VIEW}/text`;
const ITEMS = "/api/v1/plugins/references/libraries/remote/items";

/**
 * Adds a book with files
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} key of the book
 * @param {string} title
 * @param {Record<string, string|Buffer>} files contents by the names
 * @returns {Promise<string[]>} keys of the attachments
 */
async function addFiles(page, key, title, files) {
  await addItems(page, "remote", [{ key, type: "book", fields: { title } }]);
  const keys = [];
  for (const [name, content] of Object.entries(files)) {
    const url = `${ITEMS}/${key}/files?name=${encodeURIComponent(name)}`;
    const response = await page.request.post(url, { data: Buffer.from(content), headers: { "Content-Type": "text/plain" } });
    keys.push((await response.json()).key);
  }
  return keys;
}

/**
 * Opens the first file of an item
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} title
 * @returns {Promise<void>}
 */
async function openFile(page, title) {
  await openLibrary(page, "remote");
  await row(page, title).click();
  await widget(page, `${EDITOR}/toolbar/attachments`).click();
  await widget(page, `${ATTACHMENTS}/list/item-0`).click();
}

/**
 * @param {import("@playwright/test").Page} page
 * @param {string} key of the attachment
 * @returns {Promise<string>} what is in the file
 */
async function read(page, key) {
  return (await page.request.get(`${ITEMS}/${key}/file`)).text();
}

test("a text file is edited, also by two people and in a window", async ({ page, browser }) => {
  const title = "With a text file";
  await login(page, "ann");
  const [key] = await addFiles(page, "TEXTEDIT", title, { "Größe.TXT": "Größe\r\n<b>two</b>\r\n" });
  await openFile(page, title);
  await expect(widget(page, TEXT)).toHaveValue("Größe\n<b>two</b>\n");

  // Leaving the text saves it, and so does the key. The ends of the lines stay
  await widget(page, TEXT).fill("Größe\nthree\n");
  await widget(page, TEXT).press("Tab");
  await expect.poll(() => read(page, key)).toBe("Größe\r\nthree\r\n");
  await widget(page, TEXT).fill("four");
  await widget(page, TEXT).press("ControlOrMeta+s");
  await expect.poll(() => read(page, key)).toBe("four");
  await expect(widget(page, TEXT)).toBeFocused();

  // Changes of others appear, unless the user is writing
  const other = await (await browser.newContext()).newPage();
  await login(other, "carl");
  await openFile(other, title);
  await expect(widget(other, TEXT)).toHaveValue("four");
  await widget(other, TEXT).fill("five");
  await widget(other, TEXT).press("Tab");
  await expect(widget(page, TEXT)).toHaveValue("five");
  await widget(page, TEXT).fill("mine");
  await widget(other, TEXT).fill("six");
  await widget(other, TEXT).press("Tab");
  await expect.poll(() => read(page, key)).toBe("six");
  await expect(widget(page, TEXT)).toHaveValue("mine");
  await widget(page, TEXT).press("Tab");
  await expect(widget(page, "application/dialog/message")).toContainText("Somebody else has changed the file “Größe.TXT”");
  await widget(page, "application/dialog/choice-theirs").click();
  await expect(widget(page, TEXT)).toHaveValue("six");
  await widget(page, TEXT).fill("mine again");
  await widget(other, TEXT).fill("seven");
  await widget(other, TEXT).press("Tab");
  await expect.poll(() => read(page, key)).toBe("seven");
  await widget(page, TEXT).press("Tab");
  await widget(page, "application/dialog/choice-mine").click();
  await expect.poll(() => read(page, key)).toBe("mine again");
  await expect(widget(other, TEXT)).toHaveValue("mine again");
  await other.context().close();

  // Closing a window saves too
  const [popup] = await Promise.all([page.waitForEvent("popup"), widget(page, `${ATTACHMENTS}/viewer/toolbar/detach`).click()]);
  const text = popup.locator('[data-qx-object-id$="/viewer/text_editor/text"]');
  await expect(text).toHaveValue("mine again");
  await text.fill("from the window");
  await popup.close();
  await expect.poll(() => read(page, key)).toBe("from the window");
});

test("files that can only be read", async ({ page, browser }) => {
  const title = "With other files";
  await login(page, "ann");
  await addFiles(page, "TEXTREAD", title, { "old.txt": Buffer.from("Größe", "latin1"), "no-text.txt": Buffer.from([0, 1, 2]), "b.txt": "text" });
  await openFile(page, title);
  await expect(widget(page, TEXT)).toHaveValue("Größe");
  await expect(widget(page, TEXT)).toHaveAttribute("readonly");
  await expect(widget(page, `${VIEW}/message`)).toContainText("encoding");
  await widget(page, `${ATTACHMENTS}/list/item-1`).click();
  await expect(widget(page, `${VIEW}/message`)).toContainText("This is no text file.");
  await expect(widget(page, TEXT)).toBeHidden();
  await widget(page, `${ATTACHMENTS}/list/item-2`).click();
  await expect(widget(page, TEXT)).toHaveValue("text");
  await expect(widget(page, TEXT)).not.toHaveAttribute("readonly");
  await expect(widget(page, `${VIEW}/message`)).toBeHidden();

  // Bob may not change anything in this library
  const other = await (await browser.newContext()).newPage();
  await login(other, "bob");
  await openFile(other, title);
  await widget(other, `${ATTACHMENTS}/list/item-2`).click();
  await expect(widget(other, TEXT)).toHaveValue("text");
  await expect(widget(other, TEXT)).toHaveAttribute("readonly");
  await other.context().close();
});
