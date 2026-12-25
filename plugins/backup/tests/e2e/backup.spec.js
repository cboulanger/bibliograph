import { expect, test } from "@playwright/test";
import { addItems, choose, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const WINDOW = "application/workspace/references/backup";
const LIBRARY = "application/toolbar/library";

test("create and restore a backup", async ({ page }) => {
  await login(page, "mia");
  await openLibrary(page, "restored");
  await addItems(page, "restored", [{ type: "book", fields: { title: "In the backup" } }]);
  await expect(row(page, "In the backup")).toBeVisible();
  await choose(page, LIBRARY, "backup");
  await expect(widget(page, `${WINDOW}/message`)).toHaveText("There are no backups yet.");
  await widget(page, `${WINDOW}/create`).click();
  await expect(widget(page, `${WINDOW}/message`)).toHaveText("The backup was created.");
  await widget(page, `${WINDOW}/close`).click();

  await addItems(page, "restored", [{ type: "book", fields: { title: "Added later" } }]);
  await row(page, "Added later").click();
  await choose(page, LIBRARY, "backup");
  await widget(page, `${WINDOW}/list`).getByText("made by hand").click();
  await widget(page, `${WINDOW}/restore`).click();
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${WINDOW}/message`)).toHaveText("The library was restored.");
  await expect(widget(page, `${WINDOW}/list`).getByText("before restoring another one")).toBeVisible();
  await expect(row(page, "Added later")).toHaveCount(0);
  await expect(row(page, "In the backup")).toBeVisible();
  await widget(page, `${WINDOW}/close`).click();
  await expect(widget(page, WINDOW)).toHaveCount(0);
});

test("libraries of other systems have no backups here", async ({ page }) => {
  await login(page, "mia");
  await openLibrary(page, "remote");
  await choose(page, LIBRARY, "backup");
  await expect(widget(page, "application/dialog/message")).toContainText("belongs to another system");
});
