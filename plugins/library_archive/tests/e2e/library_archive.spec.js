import { expect, test } from "@playwright/test";
import { addItems, choose, login, logout, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const EXPORT = "application/toolbar/library/library_archive";
const ADMIN = "application/toolbar/admin";
const DIALOG = `${ADMIN}/library_archive/dialog`;

/**
 * Chooses a file for the import.
 *
 * @param {import("@playwright/test").Page} page
 * @param {string | {name: string, mimeType: string, buffer: Buffer}} file
 * @returns {Promise<void>}
 */
async function chooseArchive(page, file) {
  const chooser = page.waitForEvent("filechooser");
  await choose(page, ADMIN, "library_archive");
  await (await chooser).setFiles(file);
}

test("export a library and create another one from the archive", async ({ page }, testInfo) => {
  await login(page, "mia");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "In the archive" }, tags: ["archived"] }]);
  await expect(row(page, "In the archive")).toBeVisible();
  await choose(page, "application/toolbar/library", "library_archive");
  await expect(widget(page, "application/dialog/message")).toContainText("Export “Books”");
  const download = page.waitForEvent("download");
  await widget(page, "application/dialog/ok").click();
  const saved = await download;
  expect(saved.suggestedFilename()).toBe("books.bibliograph.zip");
  await expect(widget(page, `${EXPORT}/progress/window`)).toHaveCount(0);
  const archive = testInfo.outputPath("books.bibliograph.zip");
  await saved.saveAs(archive);
  // Tells which plugins have data in the library that are not in the archive, if other tests have added some
  if (await widget(page, "application/dialog/ok").isVisible()) {
    await widget(page, "application/dialog/ok").click();
  }
  await logout(page);

  await login(page, "admin");
  await chooseArchive(page, archive);
  await expect(widget(page, `${DIALOG}/content`)).toContainText("Items, notes and attachments:");
  await expect(widget(page, `${DIALOG}/id`)).toHaveValue("books-2");
  await widget(page, `${DIALOG}/id`).fill("remote");
  await widget(page, `${DIALOG}/name`).fill("Copy of the books");
  await page.evaluate(id => {
    const project = window.qx.core.Id.getQxObject(id);
    project.setSelection([project.getChildren().find(item => item.getLabel() === "Project of Mia")]);
  }, `${DIALOG}/project`);
  await widget(page, `${DIALOG}/import`).click();
  // The server refuses the ID, and what was entered stays
  await expect(widget(page, `${DIALOG}/problem`)).toContainText("already a library");
  await expect(widget(page, `${DIALOG}/name`)).toHaveValue("Copy of the books");
  await widget(page, `${DIALOG}/id`).fill("books-copy");
  await widget(page, `${DIALOG}/import`).click();
  await expect(widget(page, "application/dialog/message")).toContainText("The library “Copy of the books” was created.");
  await expect(widget(page, "application/dialog/message")).not.toContainText("does not belong to a project");
  await widget(page, "application/dialog/ok").click();
  await logout(page);

  await login(page, "mia");
  await openLibrary(page, "books-copy");
  await expect(row(page, "In the archive")).toBeVisible();
});

test("a file that is not an archive", async ({ page }) => {
  await login(page, "admin");
  await chooseArchive(page, { name: "wrong.zip", mimeType: "application/zip", buffer: Buffer.from("something else") });
  await expect(widget(page, "application/dialog/message")).toContainText("not a ZIP file");
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${DIALOG}/window`)).toHaveCount(0);
});

test("only managers can export a library", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await widget(page, "application/toolbar/library").click();
  await expect(widget(page, "application/toolbar/library/references-info")).toBeVisible();
  await expect(widget(page, EXPORT)).toBeHidden();
});
