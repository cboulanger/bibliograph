import { expect, test } from "@playwright/test";
import { addItems, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const COPY = "application/toolbar/clipboard-copy";
const PASTE = "application/toolbar/clipboard-paste";

test("copy to a folder and to another library", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Copied" }, tags: ["x"] }]);
  await row(page, "Copied").click();
  await widget(page, COPY).click();

  await widget(page, "application/sidebar/folders/add").click();
  await widget(page, "application/dialog/input").fill("Clipboard");
  await widget(page, "application/dialog/ok").click();
  await widget(page, "application/sidebar/folders/tree").getByText("Clipboard", { exact: true }).click();
  await expect(row(page, "Copied")).toHaveCount(0);
  await widget(page, PASTE).click();
  await expect(row(page, "Copied")).toBeVisible();

  await openLibrary(page, "remote");
  await expect(row(page, "Copied")).toHaveCount(0);
  await widget(page, PASTE).click();
  await expect(row(page, "Copied")).toBeVisible();
});
