import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const FILE = new URL("../library.bib", import.meta.url).pathname;
const TITLE = "application/workspace/references/editor/field-title";

test("build a library from a BibTeX file, edit it and export it again", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const chooser = page.waitForEvent("filechooser");
  await widget(page, "application/toolbar/import_export-import").click();
  await (await chooser).setFiles(FILE);
  await widget(page, "application/dialog/choice-folder").click();
  // One entry of the file is damaged
  await expect(widget(page, "application/dialog/message")).toContainText("4 items were imported");
  await widget(page, "application/dialog/ok").click();

  // The new folder is open
  await expect(widget(page, "application/sidebar/folders/tree").getByText("library", { exact: true })).toBeVisible();
  await row(page, "Ein Märchen").click();
  await widget(page, TITLE).fill("Ein anderes Märchen");
  await widget(page, TITLE).press("Tab");
  await expect(row(page, "Ein anderes Märchen")).toBeVisible();

  const download = page.waitForEvent("download");
  await widget(page, "application/toolbar/import_export-export").click();
  await widget(page, "application/toolbar/import_export-export/bibtex-shown").click();
  const saved = await download;
  expect(saved.suggestedFilename()).toBe("books.bib");
  const text = await readFile(await saved.path(), "utf-8");
  expect(text).toContain("Ein anderes {Märchen}");
  for (const name of ["Knuth, Donald E.", "van Beethoven, Ludwig", "{World Bank}", "von Goethe, Johann Wolfgang", "Galois, Évariste"]) {
    expect(text).toContain(name);
  }
});
