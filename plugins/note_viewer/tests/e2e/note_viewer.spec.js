import { expect, test } from "@playwright/test";
import { addItems, detachEditorPage, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const NOTES = `${EDITOR}/notes`;
const VIEW = `${NOTES}/viewer/note_viewer`;

test("a note with its formatting, but without anything dangerous", async ({ page }) => {
  const loaded = [];
  page.on("request", request => request.url().includes("tracker") && loaded.push(request.url()));
  page.on("dialog", dialog => loaded.push(dialog.message()));
  await login(page, "bob");
  const ann = await page.context().browser().newContext({ baseURL: new URL(page.url()).origin });
  const editor = await ann.newPage();
  await login(editor, "ann");
  const note = `<div data-schema-version="9"><h1>Heading</h1>
    <p>Some <strong>bold</strong> text, <span style="background-color: rgb(255, 212, 0)">marked</span></p>
    <blockquote><p>Quoted</p></blockquote><table><tr><td>Cell</td></tr></table>
    <p><a href="https://example.org/">Good</a> <a href="javascript:alert(1)">Bad</a></p>
    <img src="https://tracker.example.org/a.png" onerror="alert(2)"><script>alert(3)</script>
    <meta http-equiv="refresh" content="0; url=https://tracker.example.org/"><svg onload="alert(4)"></svg></div>`;
  await addItems(editor, "books", [
    { key: "SHOWNOTE", type: "book", fields: { title: "With a formatted note" } },
    { type: "note", parent: "SHOWNOTE", fields: { note } }
  ]);
  await openLibrary(page, "books");
  await row(page, "With a formatted note").click();
  await widget(page, `${EDITOR}/toolbar/notes`).click();
  await widget(page, `${NOTES}/list/item-0`).click();
  const frame = widget(page, VIEW).contentFrame();
  await expect(frame.locator("h1")).toHaveText("Heading");
  await expect(frame.locator("strong")).toHaveText("bold");
  await expect(frame.locator("span")).toHaveCSS("background-color", "rgb(255, 212, 0)");
  await expect(frame.locator("blockquote")).toHaveCSS("border-left-width", "3px");
  await expect(frame.locator("td")).toHaveText("Cell");
  await expect(frame.getByText("Good")).toHaveAttribute("href", "https://example.org/");
  await expect(frame.getByText("Bad")).not.toHaveAttribute("href");
  await expect(frame.locator("script, svg, body meta, img[src]")).toHaveCount(0);
  // Bob may only read, so there is no choice of viewers
  await expect(widget(page, `${NOTES}/viewer/toolbar/note_viewer`)).toBeHidden();

  // The same in a window, also after a change by somebody else
  const [popup] = await Promise.all([page.waitForEvent("popup"), widget(page, `${NOTES}/viewer/toolbar/detach`).click()]);
  const other = popup.locator('[data-qx-object-id$="/viewer/note_viewer"]').contentFrame();
  await expect(other.locator("h1")).toHaveText("Heading");
  await expect(popup).toHaveTitle("Heading");
  const url = "/api/v1/plugins/references/libraries/books/items";
  const [child] = await (await editor.request.get(`${url}/SHOWNOTE/children`)).json();
  await addItems(editor, "books", [{ key: child.key, version: child.version, fields: { note: "<h1>Changed</h1>" } }]);
  await expect(other.locator("h1")).toHaveText("Changed");
  await expect(popup).toHaveTitle("Changed");
  await popup.close();

  // The whole page can move too, with the note that it shows
  await widget(page, `${NOTES}/list/item-0`).click();
  await expect(frame.locator("h1")).toHaveText("Changed");
  const notes = await detachEditorPage(page, "notes");
  await expect(widget(notes, VIEW).contentFrame().locator("h1")).toHaveText("Changed");
  await notes.close();
  await expect(frame.locator("h1")).toHaveText("Changed");
  expect(loaded).toEqual([]);
  await ann.close();
});
