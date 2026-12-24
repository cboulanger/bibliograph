import { expect, test } from "@playwright/test";
import { addItems, chooseItemAction, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

test("copy to a folder and to another library", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Copied" }, tags: ["x"] }]);
  await row(page, "Copied").click();
  await chooseItemAction(page, "clipboard-copy");

  await widget(page, "application/sidebar/folders/toolbar/add").click();
  await widget(page, "application/dialog/input").fill("Clipboard");
  await widget(page, "application/dialog/ok").click();
  await widget(page, "application/sidebar/folders/tree").getByText("Clipboard", { exact: true }).click();
  await expect(row(page, "Copied")).toHaveCount(0);
  await chooseItemAction(page, "clipboard-paste");
  await expect(row(page, "Copied")).toBeVisible();

  await openLibrary(page, "remote");
  await expect(row(page, "Copied")).toHaveCount(0);
  await chooseItemAction(page, "clipboard-paste");
  await expect(row(page, "Copied")).toBeVisible();
});
