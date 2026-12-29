import { expect, test } from "@playwright/test";
import {
  addItems,
  chooseItemAction,
  drag,
  EDITOR,
  expectDropTarget,
  login,
  openLibrary,
  PASSWORD,
  PROJECTS,
  row,
  treeNode,
  widget
} from "../../../../tests/e2e/helpers.js";

test("copy to a folder and to another library", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Copied" }, tags: ["x"] }]);
  await row(page, "Copied").click();
  await chooseItemAction(page, "clipboard-copy");

  await widget(page, "application/sidebar/folders/toolbar/add").click();
  await widget(page, "application/dialog/input").fill("Clipboard");
  await widget(page, "application/dialog/ok").click();
  await widget(page, PROJECTS).getByText("Clipboard", { exact: true }).click();
  await expect(row(page, "Copied")).toHaveCount(0);
  await chooseItemAction(page, "clipboard-paste");
  await expect(row(page, "Copied")).toBeVisible();

  await openLibrary(page, "remote");
  await expect(row(page, "Copied")).toHaveCount(0);
  await chooseItemAction(page, "clipboard-paste");
  await expect(row(page, "Copied")).toBeVisible();
});

test("drag to a folder of another library", async ({ page }) => {
  const response = await page.request.post("/api/v1/session", { data: { username: "ann", password: PASSWORD } });
  expect(response.ok()).toBe(true);
  const [{ key }] = await (
    await page.request.post("/api/v1/plugins/folders/libraries/remote/folders", { data: [{ name: "Copies by dragging" }] })
  ).json();
  await page.goto("/");
  await openLibrary(page, "remote");
  await expect(treeNode(page, "remote", key)).toBeVisible();
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "book", fields: { title: "Dragged elsewhere" } }]);
  const item = row(page, "Dragged elsewhere");

  // Ann cannot change this library, and the item is in the open one already
  await drag(page, item, treeNode(page, "old"), () => expectDropTarget(page, treeNode(page, "old"), null));
  await drag(page, item, treeNode(page, "books"), () => expectDropTarget(page, treeNode(page, "books"), null));
  await drag(page, item, treeNode(page, "remote"), async () => {
    await expectDropTarget(page, treeNode(page, "remote"), "copy");
    await page.keyboard.press("Escape");
    await expect(treeNode(page, "remote")).toHaveCSS("outline-style", "none");
  });

  const folder = treeNode(page, "remote", key);
  await drag(page, item, folder, () => expectDropTarget(page, folder, "copy"));
  await expect(folder).toHaveCSS("outline-style", "none");
  await expect(folder).toHaveText(/dragging1$/);
  await expect(item).toBeVisible();

  await folder.click();
  await expect(widget(page, "application/workspace/references/list/location/library")).toContainText("Remote books");
  await item.click();
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  const relations = `${EDITOR}/relations`;
  await expect(widget(page, `${relations}/heading-0`)).toContainText("is the same as");
  await widget(page, `${relations}/heading-0`).click(); // It is folded, because "Locations" shows it too
  await expect(widget(page, `${relations}/relation-0/target`)).toHaveText("Dragged elsewhere");
});
