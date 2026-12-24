import { expect, test } from "@playwright/test";
import { addItems, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const PANEL = "application/sidebar/trash";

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
      await widget(page, "application/toolbar/references-delete").click();
      await expect(row(page, title)).toHaveCount(0);
    }
    await expect(widget(page, `${PANEL}/empty`)).toBeHidden();

    // Restore
    await widget(page, `${PANEL}/open`).click();
    await expect(row(page, "Gone")).toBeVisible();
    await row(page, "Restored").click();
    await widget(page, `${PANEL}/restore`).click();
    await expect(row(page, "Restored")).toHaveCount(0);

    // Delete for good
    await row(page, "Gone").click();
    await widget(page, "application/toolbar/references-delete").click();
    await widget(page, "application/dialog/ok").click();
    await expect(row(page, "Gone")).toHaveCount(0);

    await widget(page, "application/sidebar/folders/tree").getByText("All items", { exact: true }).click();
    await expect(row(page, "Restored")).toBeVisible();
    await expect(row(page, "Gone")).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}
