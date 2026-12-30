import { expect, test } from "@playwright/test";
import {
  addItems,
  choose,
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

test("copy a folder with everything in it", async ({ page }) => {
  await login(page, "ann");
  const post = async (path, data) => {
    const response = await page.request.post(`/api/v1/plugins/${path}`, { data });
    expect(response.ok()).toBe(true);
    return response.json();
  };
  const add = async (library, name, parent) =>
    (await post(`folders/libraries/${library}/folders`, [{ name, parent }]))[0].key;
  const folders = async () => (await page.request.get("/api/v1/plugins/folders/libraries/remote/folders")).json();
  const outer = await add("books", "Outer folder");
  const inner = await add("books", "Inner folder", outer);
  const target = await add("remote", "Target of folders");
  await addItems(page, "books", [{ type: "book", fields: { title: "In the inner folder" }, folders: [inner] }]);
  await openLibrary(page, "remote");
  await expect(treeNode(page, "remote", target)).toBeVisible();
  await openLibrary(page, "books");
  const source = treeNode(page, "books", outer);
  await expect(source).toBeVisible();

  // Ann cannot change this library
  await drag(page, source, treeNode(page, "old"), () => expectDropTarget(page, treeNode(page, "old"), null));
  await drag(page, source, treeNode(page, "remote", target), () =>
    expectDropTarget(page, treeNode(page, "remote", target), "copy")
  );
  const copyOf = async (name, parent) => (await folders()).find(each => each.name === name && each.parent === parent)?.key;
  await expect.poll(() => copyOf("Outer folder", target)).toBeTruthy();
  const dragged = await copyOf("Outer folder", target);
  await expect.poll(() => copyOf("Inner folder", dragged)).toBeTruthy();
  await expect(source).toBeVisible();

  // The copy is there without loading the page again
  await openLibrary(page, "remote");
  await page.evaluate(
    async folder => {
      const manager = window.qx.core.Init.getApplication().getManager();
      await manager.call(window.bibliograph.plugins.references.api.actions.show, { folder });
    },
    await copyOf("Inner folder", dragged)
  );
  await expect(row(page, "In the inner folder")).toBeVisible();
  await expect(treeNode(page, "remote", dragged)).toBeVisible();

  // The same with the menu. In its own library, a folder cannot be pasted
  const menu = "application/sidebar/folders/toolbar/menu";
  await treeNode(page, "books", outer).click({ button: "right" });
  await widget(page, `${menu}/clipboard-copy-folder`).click();
  const canPaste = () => page.evaluate(id => window.qx.core.Id.getQxObject(id).getEnabled(), `${menu}/clipboard-paste-folder`);
  const hasContent = () =>
    page.evaluate(() => {
      const manager = window.qx.core.Init.getApplication().getManager();
      return Boolean(manager.store.get(window.bibliograph.plugins.clipboard.api.state.content)?.folder);
    });
  await expect.poll(hasContent).toBe(true);
  expect(await canPaste()).toBe(false);
  await treeNode(page, "remote").click();
  await expect(widget(page, "application/workspace/references/list/location/library")).toContainText("Remote books");
  await expect.poll(canPaste).toBe(true);
  await choose(page, menu, "clipboard-paste-folder");
  await expect.poll(() => copyOf("Outer folder", null)).toBeTruthy();
  const pasted = await copyOf("Outer folder", null);
  await expect(treeNode(page, "remote", pasted)).toBeVisible();
  await expect.poll(() => copyOf("Inner folder", pasted)).toBeTruthy();
});
