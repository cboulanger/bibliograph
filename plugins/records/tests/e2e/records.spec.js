import { expect, test } from "@playwright/test";
import { addItems, choose, EDITOR, login, openLibrary, openTab, row, widget } from "../../../../tests/e2e/helpers.js";

const SECTION = `${EDITOR}/relations/records`;
const FIND = "application/workspace/references/records-find";
const COMPARE = "application/workspace/references/records-compare";
const KEY = "RECORDS1";
const URL = "/api/v1/plugins/references/libraries/books";

const ADMIN = "application/toolbar/admin";
const PLUGINS = `${ADMIN}/access_admin-plugins/window/plugins`;
const LIST = `${PLUGINS}/details/settings/form/setting-databases`;

test("administrators sort the databases", async ({ page }) => {
  await login(page, "admin");
  const reset = () => page.request.put("/api/v1/plugins/access_admin/plugin-settings/records", { data: { databases: null } });
  const databases = async () => (await (await page.request.get("/api/v1/plugins/records/databases")).json()).map(({ id }) => id);
  await reset();
  const [first, second, third] = await databases();
  await choose(page, ADMIN, "access_admin-plugins");
  await widget(page, `${PLUGINS}/search`).fill("Records in databases");
  await widget(page, `${PLUGINS}/list`).getByText("Records in databases").click();
  await openTab(page, `${PLUGINS}/details/tabs/settings`);
  await expect(widget(page, `${LIST}/row-${first}`)).toBeVisible();
  await expect(widget(page, `${LIST}/add`)).toHaveCount(0);
  await expect(widget(page, `${LIST}/enabled-${first}`)).toBeVisible();

  // With the keyboard, because the button keeps the focus
  await widget(page, `${LIST}/down-${first}`).click();
  await expect.poll(async () => (await databases()).slice(0, 3)).toEqual([second, first, third]);
  const top = async id => (await widget(page, `${LIST}/row-${id}`).boundingBox())?.y ?? 0;
  await expect.poll(async () => (await top(first)) > (await top(second))).toBe(true);
  await expect(widget(page, `${LIST}/down-${first}`)).toBeFocused();
  await page.keyboard.press("Enter");
  await expect.poll(async () => (await databases()).slice(0, 3)).toEqual([second, third, first]);
  await expect.poll(async () => (await top(first)) > (await top(third))).toBe(true);

  // With the mouse
  const from = await widget(page, `${LIST}/row-${first}`).boundingBox();
  const to = await widget(page, `${LIST}/row-${second}`).boundingBox();
  await page.mouse.move(from.x + 150, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + 150, to.y + to.height / 2 + 3, { steps: 8 });
  await page.mouse.move(to.x + 150, to.y + to.height / 2, { steps: 3 });
  await page.mouse.up();
  await expect.poll(async () => (await databases()).slice(0, 3)).toEqual([first, second, third]);
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/databases.png` });
  await reset();
});

// The answers are in `web.json` of crossref and openalex. The catalogues do not answer
test("link an item with its records, and take over what is missing", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Carberry", given: "Josiah" }];
  const fields = { title: "Quitte with records", DOI: "10.1000/first", date: "2009" };
  await addItems(page, "books", [{ key: KEY, type: "journalArticle", fields, creators }]);
  await page.evaluate(async search => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.show, { search });
  }, "Quitte");
  await row(page, "Quitte with records").click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText("Quitte with records");
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await expect(widget(page, `${SECTION}/doi/target`)).toHaveText("doi.org/10.1000/first");

  await widget(page, `${SECTION}/find`).click();
  await expect(widget(page, `${FIND}/record-openalex-0`)).toBeVisible();
  await expect(widget(page, `${FIND}/record-crossref-0`)).toBeVisible();
  await expect(widget(page, `${FIND}/message`)).not.toContainText("Waiting");
  // The title differs, so nothing is ticked
  await widget(page, `${FIND}/record-openalex-0`).click();
  await widget(page, `${FIND}/record-crossref-0`).click();
  await widget(page, `${FIND}/save`).click();
  await expect(widget(page, `${SECTION}/record-1/target`)).toBeVisible();
  await expect(widget(page, SECTION)).toContainText("api.crossref.org/works/10.1000/first");
  await expect(widget(page, SECTION)).toContainText("openalex.org/W1000");
  // The list below does not repeat them
  await expect(widget(page, `${EDITOR}/relations/empty`)).toBeVisible();

  const { statements } = await (await page.request.get(`${URL}/items/${KEY}`)).json();
  const crossref = statements.findIndex(({ object }) => object.includes("crossref"));
  await widget(page, `${SECTION}/record-${crossref}/compare`).click();
  await expect(widget(page, `${COMPARE}/links-creators`)).toBeVisible();
  await expect(widget(page, COMPARE)).toContainText("Carberry, Josiah: ORCID");
  await expect(widget(page, COMPARE)).toContainText("2008-08-14");
  await widget(page, `${COMPARE}/save`).click();
  await expect
    .poll(async () => (await (await page.request.get(`${URL}/items/${KEY}`)).json()).fields)
    .toMatchObject({ date: "2009", title: "Quitte with records", publicationTitle: "Journal of Findings", volume: "5" });
  const item = await (await page.request.get(`${URL}/items/${KEY}`)).json();
  expect(item.creators[0].pids).toEqual(["https://orcid.org/0000-0002-1825-0097"]);

  await widget(page, `${SECTION}/record-1/remove`).click();
  await expect(widget(page, `${SECTION}/record-1`)).toHaveCount(0);
  await expect(widget(page, `${SECTION}/record-0`)).toBeVisible();

  const { version } = await (await page.request.get(`${URL}/items/${KEY}`)).json();
  await page.request.post(`${URL}/deleted-items`, { data: { [KEY]: version } });
});

test("link the selected items with their records", async ({ page }) => {
  const LIST_VIEW = "application/workspace/references/list";
  const KEYS = ["RECORDS2", "RECORDS3"];
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Carberry", given: "Josiah" }];
  const fields = { title: "The first finding", DOI: "10.1000/first", date: "2008" };
  await addItems(page, "books", [
    { key: KEYS[0], type: "journalArticle", fields, creators },
    { key: KEYS[1], type: "journalArticle", fields: { title: "The first finding", date: "1950" }, creators }
  ]);
  await page.evaluate(async ([search, keys]) => {
    const manager = window.qx.core.Init.getApplication().getManager();
    const { actions } = window.bibliograph.plugins.references.api;
    await manager.call(actions.show, { search });
    await manager.call(actions.select, keys);
  }, ["first finding", KEYS]);
  await widget(page, `${LIST_VIEW}/toolbar/menu`).click();
  await widget(page, `${LIST_VIEW}/toolbar/menu/records`).click();
  const dialog = widget(page, "application/dialog");
  await expect(dialog).toContainText("OpenAlex");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/question.png` });
  await widget(page, "application/dialog/ok").click();
  await expect(dialog).toContainText("New links: 1.", { timeout: 30_000 });
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/result.png` });
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${LIST_VIEW}/toolbar/status/records`)).toBeHidden();
  const items = await Promise.all(KEYS.map(async key => (await page.request.get(`${URL}/items/${key}`)).json()));
  expect(items.map(({ statements }) => statements.map(({ object }) => object))).toEqual([["https://openalex.org/W1000"], []]);
  // Only the item that needs a decision is selected
  await expect(widget(page, `${EDITOR}/title`)).toContainText("1950");
  const versions = Object.fromEntries(items.map(({ key, version }) => [key, version]));
  await page.request.post(`${URL}/deleted-items`, { data: versions });
});
