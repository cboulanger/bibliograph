import { expect, test } from "@playwright/test";
import { addItems, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const WINDOW = "application/workspace/references/citations";

test("copy a bibliography", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Knuth", given: "Donald E." }];
  const fields = { title: "Literate <i>Programming</i> <script>", date: "1984", publisher: "CSLI" };
  await addItems(page, "books", [{ type: "book", fields, creators }]);
  await row(page, "Knuth, Donald E.").click();
  await widget(page, "application/toolbar/citations").click();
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
  await widget(page, "application/toolbar/citations").click();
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
