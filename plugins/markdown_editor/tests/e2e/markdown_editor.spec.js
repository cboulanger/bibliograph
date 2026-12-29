import { expect, test } from "@playwright/test";
import { addItems, detachEditorPage, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const NOTES = `${EDITOR}/notes`;
const MARKDOWN = `${NOTES}/viewer/markdown_editor/editor`;
const TEXT = `${MARKDOWN}/text`;

/**
 * Opens the notes of an item
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} user
 * @param {string} library
 * @param {string} title
 * @returns {Promise<void>}
 */
async function openNotes(page, user, library, title) {
  await login(page, user);
  await openLibrary(page, library);
  await row(page, title).click();
  await widget(page, `${EDITOR}/toolbar/notes`).click();
}

/**
 * @param {import("@playwright/test").Page} page
 * @param {string} library
 * @param {string} key of the item
 * @returns {Promise<string[]>} the HTML of its notes
 */
async function readNotes(page, library, key) {
  const response = await page.request.get(`/api/v1/plugins/references/libraries/${library}/items/${key}/children`);
  return (await response.json()).map(({ fields }) => fields.note ?? "");
}

for (const library of ["books", "remote"]) {
  test(`writing notes in ${library}`, async ({ page, browser }) => {
    const [key, title] = [`MARK${library.slice(0, 4).toUpperCase()}`, `Markdown in ${library}`];
    await login(page, "ann");
    await addItems(page, library, [{ key, type: "book", fields: { title } }]);
    await openLibrary(page, library);
    await row(page, title).click();
    await widget(page, `${EDITOR}/toolbar/notes`).click();

    // A new note is opened in the editor, and the user can write at once
    await widget(page, `${NOTES}/toolbar/add`).click();
    await expect(widget(page, TEXT)).toBeFocused();
    await page.keyboard.type("First <line>");
    await page.keyboard.press("Enter");
    await page.keyboard.type("bold");
    await page.keyboard.press("Shift+Home");
    await widget(page, `${MARKDOWN}/toolbar/bold`).click();
    await expect(widget(page, TEXT)).toHaveValue("First <line>\n**bold**");
    await widget(page, `${MARKDOWN}/toolbar/preview`).click();
    await expect(widget(page, `${MARKDOWN}/result`).locator("strong")).toHaveText("bold");
    await widget(page, `${MARKDOWN}/toolbar/preview`).click();
    await expect.poll(() => readNotes(page, library, key)).toEqual(["<p>First &lt;line&gt;<br>\n<strong>bold</strong></p>"]);
    await expect(widget(page, `${NOTES}/list/item-0`)).toContainText("First <line>");

    // Somebody else changes it while the user is writing
    const other = await (await browser.newContext()).newPage();
    await openNotes(other, "carl", library, title);
    await widget(other, `${NOTES}/list/item-0`).click();
    await widget(other, `${NOTES}/viewer/toolbar/markdown_editor`).click();
    await expect(widget(other, TEXT)).toHaveValue("First <line>\n**bold**");
    await widget(page, TEXT).focus();
    await page.keyboard.press("Control+End");
    await page.keyboard.type(" mine");
    await widget(other, TEXT).fill("Of Carl");
    await widget(other, TEXT).press("Tab");
    await expect(widget(page, `${NOTES}/list/item-0`)).toContainText("Of Carl");
    await expect(widget(page, TEXT)).toHaveValue(/ mine$/);
    await expect(widget(page, TEXT)).toBeFocused();
    await widget(page, TEXT).press("Tab");
    await expect(widget(page, "application/dialog/message")).toContainText("Somebody else has changed");
    await widget(page, "application/dialog/choice-theirs").click();
    await expect(widget(page, TEXT)).toHaveValue("Of Carl");
    await other.context().close();
  });
}

test("what the user is writing is saved when the window is closed", async ({ page }) => {
  await login(page, "ann");
  await addItems(page, "books", [
    { key: "MARKWIND", type: "book", fields: { title: "Markdown in a window" } },
    { type: "note", parent: "MARKWIND", fields: { note: '<div data-schema-version="9"><p>One</p>\n</div>' } }
  ]);
  await openLibrary(page, "books");
  await row(page, "Markdown in a window").click();
  await widget(page, `${EDITOR}/toolbar/notes`).click();
  await widget(page, `${NOTES}/list/item-0`).click();
  await widget(page, `${NOTES}/viewer/toolbar/markdown_editor`).click();
  await widget(page, TEXT).fill("One [link](https://example.org)");
  await widget(page, `${MARKDOWN}/toolbar/preview`).click();
  // Otherwise a click would replace the application
  await expect(widget(page, `${MARKDOWN}/result`).locator("a")).toHaveAttribute("target", "_blank");
  await widget(page, `${MARKDOWN}/toolbar/preview`).click();
  await widget(page, TEXT).fill("One\n- two");
  const [popup] = await Promise.all([page.waitForEvent("popup"), widget(page, `${NOTES}/viewer/toolbar/detach`).click()]);
  const text = popup.locator('[data-qx-object-id$="/viewer/markdown_editor/editor/text"]');
  await expect(text).toHaveValue(/- two/);
  await text.focus();
  await popup.keyboard.press("Control+End");
  await popup.keyboard.press("Enter");
  await popup.keyboard.type("three");
  await expect(text).toHaveValue(/- two\n- three$/);
  await popup.close();
  await expect.poll(() => readNotes(page, "books", "MARKWIND")).toEqual([
    '<div data-schema-version="9"><p>One</p>\n<ul>\n<li>two</li>\n<li>three</li>\n</ul></div>'
  ]);

  // The same with the whole page
  await widget(page, `${NOTES}/list/item-0`).click();
  await widget(page, `${NOTES}/viewer/toolbar/markdown_editor`).click();
  const notes = await detachEditorPage(page, "notes");
  await widget(notes, TEXT).fill("Only this");
  await notes.close();
  await expect(widget(page, TEXT)).toHaveValue("Only this");
  await expect.poll(() => readNotes(page, "books", "MARKWIND")).toEqual(['<div data-schema-version="9"><p>Only this</p></div>']);
});

test("notes that Markdown cannot express are not changed", async ({ page }) => {
  await login(page, "ann");
  await addItems(page, "books", [
    { key: "MARKTABL", type: "book", fields: { title: "With a table" } },
    { type: "note", parent: "MARKTABL", fields: { note: "<table><tr><td>Cell</td></tr></table>" } }
  ]);
  await openLibrary(page, "books");
  await row(page, "With a table").click();
  await widget(page, `${EDITOR}/toolbar/notes`).click();
  await widget(page, `${NOTES}/list/item-0`).click();
  const button = `${NOTES}/viewer/toolbar/markdown_editor`;
  await expect(widget(page, `${NOTES}/viewer/toolbar/link`)).toBeVisible();
  const state = await page.evaluate(id => {
    const widget = window.qx.core.Id.getQxObject(id);
    return [widget.getEnabled(), String(widget.getToolTipText())];
  }, button);
  expect(state).toEqual([false, "This note has a format that Markdown does not have, such as a table or colors."]);
});
