import { expect, test } from "@playwright/test";
import { addItems, choose, EDITOR, enterCredentials, login, openLibrary, PASSWORD, row, widget } from "../../../../tests/e2e/helpers.js";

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
  await widget(page, `${PAGE}/heading-0`).click(); // Citations are folded at first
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
  expect(new URL(page.url()).hash).not.toMatch(/[#&]id=/);

  const answer = await page.request.get("/api/v1/plugins/graph/libraries/secret/items/GRAPH2");
  expect(answer.status()).toBe(404);
});

const QUERY_MENU = "application/toolbar/references-query";
const QUERIES = `${QUERY_MENU}/graph/window`;
const PERSON = "https://d-nb.info/gnd/999999990";

test.beforeAll(async ({ playwright, baseURL }) => {
  const admin = await playwright.request.newContext({ baseURL });
  await admin.post("/api/v1/session", { data: { username: "admin", password: PASSWORD } });
  const data = { base: "https://library.example.org" };
  expect((await admin.put("/api/v1/plugins/access_admin/plugin-settings/graph", { data })).ok()).toBe(true);
  await admin.dispose();
});

/**
 * Opens the window with queries.
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<void>}
 */
async function openQueries(page) {
  const heading = page.getByText("All libraries", { exact: true }).filter({ visible: true }).first();
  // While plugins are loading, new buttons can move this one away before the click
  await expect(async () => {
    await widget(page, QUERY_MENU).click();
    await expect(heading).toBeVisible({ timeout: 1000 });
  }).toPass({ timeout: 15000 });
  await widget(page, `${QUERY_MENU}/graph`).click();
  await expect(widget(page, QUERIES)).toBeVisible();
}

test("ask the graph with a ready-made query", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  // No plugin contributes to "Tools"
  await expect(widget(page, QUERY_MENU)).toBeVisible();
  await expect(widget(page, "application/toolbar/references-tools")).toBeHidden();
  const statement = { predicate: "http://purl.org/spar/cito/cites", kind: "item", object: SECOND.key };
  const author = { role: "author", family: "Asked", given: "Someone", pids: [PERSON] };
  await addItems(page, "books", [{ ...FIRST, creators: [author], statements: [statement] }, SECOND]);
  await row(page, FIRST.fields.title).click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText(FIRST.fields.title);

  await openQueries(page);
  await choose(page, `${QUERIES}/examples`, "works");
  await expect(widget(page, `${QUERIES}/text`)).toHaveValue(new RegExp(PERSON));
  await widget(page, `${QUERIES}/run`).click();
  await expect(widget(page, `${QUERIES}/message`)).toHaveText("1 result");
  const table = widget(page, `${QUERIES}/table`);
  await expect(table.getByText(FIRST.fields.title)).toBeVisible();

  const download = page.waitForEvent("download");
  await widget(page, `${QUERIES}/save`).click();
  expect((await download).suggestedFilename()).toBe("graph.csv");

  await widget(page, `${QUERIES}/text`).fill("SELECT ?cited { ?item cito:cites ?cited ; dcterms:creator ?who ; dcterms:title 'Written as Turtle' }");
  await widget(page, `${QUERIES}/text`).press("Control+Enter");
  await table.getByText(SECOND.fields.title).click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText(SECOND.fields.title);
});

test("only managers can include private data", async ({ page, browser, baseURL }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [FIRST, SECOND]);
  await openQueries(page);
  const box = widget(page, `${QUERIES}/private`);
  await expect(widget(page, `${QUERIES}/libraries`)).toContainText("Books");
  await expect(box).toBeHidden();

  const context = await browser.newContext({ baseURL });
  const other = await context.newPage();
  await login(other, "mia");
  await openLibrary(other, "books");
  await openQueries(other);
  await widget(other, `${QUERIES}/private`).click();
  await widget(other, `${QUERIES}/text`).fill("ASK { ?item dcterms:title 'Written as Turtle' }");
  await widget(other, `${QUERIES}/run`).click();
  await expect(widget(other, `${QUERIES}/message`)).toHaveText("1 result. They can contain private data, also in a file.");
  await context.close();
});

test("the list of libraries follows the open library", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await openQueries(page);
  const button = widget(page, `${QUERIES}/libraries`);
  await expect(button).toContainText("Books");
  await openLibrary(page, "remote");
  await expect(button).toContainText("Remote books");

  await button.click();
  await expect(widget(page, `${QUERIES}/libraries/remote`)).toBeVisible();
  await widget(page, `${QUERIES}/libraries/books`).click();
  await expect(button).toContainText("Books, Remote books");
});

test("the server understands all ready-made queries", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await openQueries(page);
  for (const id of ["works", "about", "citing", "printed", "coauthors", "born", "professions", "cited", "linkable"]) {
    await choose(page, `${QUERIES}/examples`, id);
    const answer = page.waitForResponse((response) => response.url().endsWith("/graph/queries"));
    await widget(page, `${QUERIES}/run`).click();
    expect((await answer).status(), id).toBe(200);
  }
});

test("mistakes and triples in the window with queries", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [FIRST, SECOND]);
  await openQueries(page);
  const text = widget(page, `${QUERIES}/text`);
  await text.fill("SELECT {");
  await widget(page, `${QUERIES}/run`).click();
  await expect(widget(page, `${QUERIES}/message`)).toContainText("not valid SPARQL");
  await text.fill("CONSTRUCT { ?item foaf:name ?title } { VALUES ?item { <GRAPH1> } ?item dcterms:title ?title }");
  await widget(page, `${QUERIES}/run`).click();
  await expect(widget(page, `${QUERIES}/turtle`)).toHaveValue(/foaf:name "Written as Turtle"/);
});
