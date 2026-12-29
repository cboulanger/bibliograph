import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const RELATIONS = `${EDITOR}/relations`;
const CITES = "http://purl.org/spar/cito/cites";
const COUNT = 120;
const KEYS = ["CITING", ...Array.from({ length: COUNT }, (_, number) => `CITED${number}`)];
const URL = "/api/v1/plugins/references/libraries/books";

test.afterEach(async ({ page }) => {
  const versions = {};
  for (const key of KEYS) {
    versions[key] = (await (await page.request.get(`${URL}/items/${key}`)).json()).version;
  }
  await page.request.post(`${URL}/deleted-items`, { data: versions });
});

test("look through what an item cites, and what cites it", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const [citing, ...cited] = KEYS;
  const title = number => `Quitte cited ${String(number).padStart(3, "0")}`;
  await addItems(page, "books", [
    {
      key: citing,
      type: "book",
      fields: { title: "Quitte citing", date: "2001" },
      statements: cited.map(object => ({ predicate: CITES, kind: "item", object }))
    },
    ...cited.map((key, number) => ({ key, type: "book", fields: { title: title(number), date: "1990" } }))
  ]);
  // The table creates only the rows that fit, and other tests add items to the same library
  await page.evaluate(async search => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.show, { search });
  }, "Quitte citing");
  await row(page, "Quitte citing").click();
  await expect(widget(page, `${EDITOR}/toolbar/citation_links-citing`)).toContainText(`(${COUNT})`);

  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await expect(widget(page, `${RELATIONS}/heading-0`)).toContainText("cites");
  await expect(widget(page, `${RELATIONS}/relation-0`)).toHaveCount(0);
  await widget(page, `${RELATIONS}/elsewhere-0`).click();

  const list = widget(page, `${EDITOR}/citation_links-citing/table`);
  await expect(list.getByText(title(0))).toBeVisible();
  await expect(list.getByText(title(COUNT - 1))).toHaveCount(0); // It is loaded when the user scrolls there
  await widget(page, `${EDITOR}/citation_links-citing/search`).fill(title(COUNT - 1));
  await expect(list.getByText(title(COUNT - 1))).toBeVisible();
  await expect(list.getByText(title(0))).toHaveCount(0);
  await widget(page, `${EDITOR}/citation_links-citing/search`).fill("nothing like this");
  await expect(widget(page, `${EDITOR}/citation_links-citing/message`)).toHaveText("Nothing found");
  await widget(page, `${EDITOR}/citation_links-citing/search`).fill(title(7));

  // It opens in the editor, and shows the other direction
  await list.getByText(title(7)).click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText(title(7));
  await expect(widget(page, `${EDITOR}/citation_links-citing/message`)).toContainText("No publications are known");
  await expect(widget(page, `${EDITOR}/toolbar/citation_links-cited_by`)).toContainText("(1)");
  await widget(page, `${EDITOR}/toolbar/citation_links-cited_by`).click();
  const others = widget(page, `${EDITOR}/citation_links-cited_by/table`);
  await expect(others.getByText("Quitte citing")).toBeVisible();
  await expect(others.getByText("is cited by")).toBeVisible();

  // A change by somebody else appears without a reload
  const { version } = await (await page.request.get(`${URL}/items/${citing}`)).json();
  await addItems(page, "books", [{ key: citing, version, statements: [] }]);
  await expect(widget(page, `${EDITOR}/citation_links-cited_by/message`)).toContainText("No items are known");
  await expect(widget(page, `${EDITOR}/toolbar/citation_links-cited_by`)).not.toContainText("(");
});
