import { expect, test } from "@playwright/test";
import { addItems, choose, chooseItemAction, LIST, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const FOLDERS = "application/sidebar/folders";

for (const library of ["books", "remote"]) {
  test(`trash of ${library}`, async ({ page }) => {
    /** @type {string[]} */
    const errors = [];
    page.on("pageerror", error => errors.push(String(error)));
    await login(page, "ann");
    await openLibrary(page, library);
    await addItems(page, library, [
      { type: "book", fields: { title: "Restored" } },
      { type: "book", fields: { title: "Gone" } }
    ]);

    // Move into the trash
    for (const title of ["Restored", "Gone"]) {
      await row(page, title).click();
      await widget(page, `${LIST}/toolbar/delete`).click();
      await expect(row(page, title)).toHaveCount(0);
    }

    // Restore
    await widget(page, `${FOLDERS}/tree/trash`).click();
    await expect(row(page, "Gone")).toBeVisible();
    await row(page, "Restored").click();
    await chooseItemAction(page, "trash-restore");
    await expect(row(page, "Restored")).toHaveCount(0);

    // Delete for good, from the table
    await row(page, "Gone").click();
    await widget(page, `${LIST}/toolbar/delete`).click();
    await widget(page, "application/dialog/ok").click();
    await expect(row(page, "Gone")).toHaveCount(0);

    await widget(page, `${FOLDERS}/tree`).getByText("All items", { exact: true }).click();
    await expect(row(page, "Restored")).toBeVisible();
    await expect(row(page, "Gone")).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}
