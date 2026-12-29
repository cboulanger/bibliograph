import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { addItems, chooseAlternative, chooseItemAction, EDITOR, LIST, login, openAlternatives, openLibrary, PROJECTS, row, widget } from "../../../../tests/e2e/helpers.js";

const FILE = new URL("../library.bib", import.meta.url).pathname;
const TITLE = `${EDITOR}/main/field-title`;

test("build a library from a BibTeX file, edit it and export it again", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const chooser = page.waitForEvent("filechooser");
  await chooseAlternative(page, "application/toolbar/references-import", "import_export");
  await (await chooser).setFiles(FILE);
  await widget(page, "application/dialog/choice-folder").click();
  // One entry of the file is damaged
  await expect(widget(page, "application/dialog/message")).toContainText("4 items were imported");
  await widget(page, "application/dialog/ok").click();

  // The new folder is open
  await expect(widget(page, PROJECTS).getByText("library", { exact: true })).toBeVisible();
  await row(page, "Ein Märchen").click();
  await widget(page, TITLE).fill("Ein anderes Märchen");
  await widget(page, TITLE).press("Tab");
  await expect(row(page, "Ein anderes Märchen")).toBeVisible();

  const download = page.waitForEvent("download");
  await chooseItemAction(page, "import_export");
  await widget(page, `${LIST}/toolbar/menu/import_export/bibtex-shown`).click();
  const saved = await download;
  expect(saved.suggestedFilename()).toBe("books.bib");
  const text = await readFile(await saved.path(), "utf-8");
  expect(text).toContain("Ein anderes {Märchen}");
  for (const name of ["Knuth, Donald E.", "van Beethoven, Ludwig", "{World Bank}", "von Goethe, Johann Wolfgang", "Galois, Évariste"]) {
    expect(text).toContain(name);
  }
});

test("export with the button in the toolbar", async ({ page }) => {
  const button = "application/toolbar/import_export";
  // Another user, because the format is remembered
  await login(page, "carl");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Exported alone" }, creators: [{ role: "author", family: "Zuse", given: "Konrad" }] }]);
  const save = async run => {
    const [download] = await Promise.all([page.waitForEvent("download"), run()]);
    return { name: download.suggestedFilename(), text: await readFile(await download.path(), "utf-8") };
  };
  const total = text => text.match(/^TY {2}-/gm).length;

  // Without a selection, a click exports the whole table
  await expect(row(page, "Exported alone").first()).toBeVisible();
  await openAlternatives(page, button);
  await widget(page, `${button}/import_export-all`).click();
  const all = await save(() => widget(page, `${button}/import_export-all/ris`).click());
  expect(all.name).toBe("books.ris");

  // The next click uses the same format
  const tooltip = () => page.evaluate(id => window.qx.core.Id.getQxObject(id).getToolTipText(), `${button}/button`);
  await expect.poll(tooltip).toBe("Export: RIS");
  expect(total((await save(() => widget(page, `${button}/button`).click())).text)).toBeGreaterThanOrEqual(total(all.text));
  await row(page, "Exported alone").first().click();
  const alone = await save(() => widget(page, `${button}/button`).click());
  expect(total(alone.text)).toBe(1);
  expect(alone.text).toContain("Exported alone");
});
