import { expect, test } from "@playwright/test";
import { addItems, chooseAlternative, chooseItemAction, detachWindow, LIST, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const WINDOW = "application/workspace/references/citations";

test("copy a bibliography", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Knuth", given: "Donald E." }];
  const fields = { title: "Literate <i>Programming</i> <script>", date: "1984", publisher: "CSLI" };
  await addItems(page, "books", [{ type: "book", fields, creators }]);
  await row(page, "Knuth, Donald E.").click();
  await chooseItemAction(page, "citations");
  // Shows the reason if there is no bibliography
  await expect(widget(page, `${WINDOW}/message`)).toHaveText("");
  await expect(widget(page, `${WINDOW}/bibliography`)).toContainText("Knuth, D. E. (1984). Literate Programming <script>");
  await expect(widget(page, `${WINDOW}/references`)).toHaveText("(Knuth, 1984)");

  // The next window has the style of the last one
  await page.evaluate(id => {
    const style = window.qx.core.Id.getQxObject(`${id}/style`);
    style.setSelection(style.getChildren().filter(item => item.getModel() === "chicago-notes-bibliography"));
  }, WINDOW);
  const chicago = "Knuth, Donald E. Literate Programming <script>. CSLI, 1984.";
  await expect(widget(page, `${WINDOW}/bibliography`)).toHaveText(chicago, { ignoreCase: true });
  await widget(page, `${WINDOW}/close`).click();
  await expect(widget(page, WINDOW)).toHaveCount(0);
  await chooseItemAction(page, "citations");
  await expect(widget(page, `${WINDOW}/bibliography`)).toHaveText(chicago, { ignoreCase: true });

  await widget(page, `${WINDOW}/copy-bibliography`).click();
  await expect(widget(page, `${WINDOW}/message`)).toHaveText("Copied.");
  const copied = await page.evaluate(async () => {
    const [item] = await navigator.clipboard.read();
    return Promise.all(["text/plain", "text/html"].map(async type => (await item.getType(type)).text()));
  });
  expect(copied[0].toLowerCase()).toBe(chicago.toLowerCase());
  expect(copied[1]).toContain("<i>");
  expect(copied[1]).not.toContain("<script");

  // Without HTTPS, browsers do not offer the clipboard
  await page.evaluate(() => Object.defineProperty(navigator.clipboard, "write", { value: undefined }));
  await widget(page, `${WINDOW}/copy-references`).click();
  await expect(widget(page, `${WINDOW}/message`)).toHaveText("Copied.");
  const note = await page.evaluate(() => navigator.clipboard.readText());
  expect(note).toContain("Donald E. Knuth");
});

test("copy a bibliography from a browser window of its own", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Orality", date: "1982" }, creators: [{ role: "author", family: "Ong", given: "Walter" }] }]);
  await row(page, "Ong, Walter").click();
  await chooseItemAction(page, "citations");
  const popup = await detachWindow(page, WINDOW);
  await expect(widget(popup, `${WINDOW}/bibliography`)).toContainText("Orality");
  await widget(popup, `${WINDOW}/copy-bibliography`).click();
  await expect(widget(popup, `${WINDOW}/message`)).toHaveText("Copied.");
  expect(await popup.evaluate(() => navigator.clipboard.readText())).toContain("Orality");

  await popup.evaluate(() => Object.defineProperty(navigator.clipboard, "write", { value: undefined }));
  await widget(popup, `${WINDOW}/copy-references`).click();
  await expect(widget(popup, `${WINDOW}/message`)).toHaveText("Copied.");
  expect(await popup.evaluate(() => navigator.clipboard.readText())).toContain("1982");

  await Promise.all([popup.waitForEvent("close"), popup.keyboard.press("Escape").catch(() => {})]);
  await expect(widget(page, WINDOW)).toHaveCount(0);
});

test("copy a bibliography with the button in the toolbar", async ({ page, context }) => {
  const button = "application/toolbar/citations";
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Amusing ourselves", date: "1985" }, creators: [{ role: "author", family: "Zipf", given: "Neil" }] }]);
  // The menu can have entries of other plugins, which need no items
  const isPossible = () => page.evaluate(id => ["button", "citations-bibliography"].map(part => window.qx.core.Id.getQxObject(`${id}/${part}`).getEnabled()), button);
  expect(await isPossible()).toEqual([false, false]);
  await row(page, "Zipf, Neil").click();
  await expect.poll(isPossible).toEqual([true, true]);

  await chooseAlternative(page, button, "citations-bibliography");
  await expect(widget(page, `${LIST}/toolbar/status/citations`)).toHaveText("Copied.");
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(/amusing ourselves/i);
  await page.evaluate(() => Object.defineProperty(navigator.clipboard, "write", { value: undefined }));
  await chooseAlternative(page, button, "citations-references");
  // A reference begins with the given name, a bibliography with the family name
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toContain("Neil Zipf");

  // A click does the same as the first entry
  await widget(page, `${button}/button`).click();
  await expect(widget(page, `${WINDOW}/bibliography`)).toContainText(/amusing ourselves/i);
});
