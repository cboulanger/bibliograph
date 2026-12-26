import { expect, test } from "@playwright/test";
import { addItems, EDITOR, enterCredentials, login, openLibrary, PASSWORD, row, widget } from "../../../../tests/e2e/helpers.js";

const PAGE = `${EDITOR}/relations`;
const WINDOW = "application/workspace/references/relations-text";
const ITEMS = "/api/v1/plugins/references/libraries/books";

const [FIRST, SECOND] = [
  { key: "GRAPH1", type: "book", fields: { title: "Written as Turtle", date: "1888" } },
  { key: "GRAPH2", type: "book", fields: { title: "Mentioned in Turtle", date: "1888" } }
];

test.afterEach(async ({ page }) => {
  // The table of other tests shows only as many rows as fit
  const versions = {};
  for (const { key } of [FIRST, SECOND]) {
    versions[key] = (await (await page.request.get(`${ITEMS}/items/${key}`)).json()).version;
  }
  await page.request.post(`${ITEMS}/deleted-items`, { data: versions });
});

test("edit relations as Turtle", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [FIRST, SECOND]);
  await row(page, FIRST.fields.title).click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText(FIRST.fields.title);
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await widget(page, `${PAGE}/graph`).click();

  const text = widget(page, `${WINDOW}/text`);
  await text.fill("<> cito:cites <GRAPH2> ;\n  cito:cites [] .");
  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${WINDOW}/message`)).toContainText("without an address");
  await text.fill('<> cito:cites <GRAPH2> {| schema:startDate "1990"^^xsd:gYear |} .');
  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${PAGE}/relation-0/target`)).toHaveText(`(1888): ${SECOND.fields.title}`);
  await expect(widget(page, `${PAGE}/relation-0/note`)).toHaveText("from 1990");

  await widget(page, `${PAGE}/graph`).click();
  await expect(text).toHaveValue(/cito:cites <GRAPH2> ~ <urn:uuid:[-0-9a-f]+>\s+\{\| schema:startDate "1990"\^\^xsd:gYear \|\}/);
  await text.fill("");
  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${PAGE}/empty`)).toBeVisible();
});

test("the address of an item opens it after the login", async ({ page }) => {
  await login(page, "ann");
  await addItems(page, "books", [FIRST, SECOND]);
  await page.context().clearCookies();
  await page.goto("/id/books/GRAPH2");
  await enterCredentials(page, "ann", PASSWORD);
  await expect(widget(page, `${EDITOR}/title`)).toContainText(SECOND.fields.title);
  expect(new URL(page.url()).hash).toBe("");

  const answer = await page.request.get("/api/v1/plugins/graph/libraries/secret/items/GRAPH2");
  expect(answer.status()).toBe(404);
});
