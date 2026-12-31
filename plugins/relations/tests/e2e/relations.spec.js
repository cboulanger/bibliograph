import { expect, test } from "@playwright/test";
import { addItems, detachEditorPage, drag, EDITOR, expectDropTarget, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const PAGE = `${EDITOR}/relations`;
const WINDOW = "application/workspace/references/relation";

/** @type {() => Promise<void>} */
let cleanUp = async () => {};

/**
 * Selects an item and shows its relations
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} title
 * @returns {Promise<void>}
 */
async function openRelations(page, title) {
  await row(page, title).click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText(title);
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await expect(widget(page, `${PAGE}/add`)).toBeVisible();
}

/**
 * Adds items, and deletes them when the test ends: the table of other tests shows only as many rows as fit
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} library
 * @param {Array<{key: string} & Record<string, unknown>>} items
 * @returns {Promise<void>}
 */
async function addForNow(page, library, items) {
  await addItems(page, library, items);
  cleanUp = async () => {
    const url = `/api/v1/plugins/references/libraries/${library}`;
    const versions = {};
    for (const { key } of items) {
      versions[key] = (await (await page.request.get(`${url}/items/${key}`)).json()).version;
    }
    await page.request.post(`${url}/deleted-items`, { data: versions });
  };
}

test.afterEach(() => cleanUp());

/**
 * Types into a field for a predicate, and chooses the first one that was found
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id
 * @param {string} text
 * @returns {Promise<void>}
 */
async function find(page, id, text) {
  const input = widget(page, `${WINDOW}/${id}`).locator("input");
  await input.fill(text);
  await input.press("Enter");
}

/**
 * Chooses an entry of a select box in the window
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} id
 * @param {string} model
 * @returns {Promise<void>}
 */
async function select(page, id, model) {
  await page.evaluate(
    ([name, value]) => {
      const box = window.qx.core.Id.getQxObject(name);
      box.setSelection([box.getChildren().find(item => item.getModel() === value)]);
    },
    [`${WINDOW}/${id}`, model]
  );
}

for (const library of ["books", "remote"]) {
  test(`relate two items in the library “${library}”`, async ({ page }) => {
    const [first, second] = ["Relating", "Related"].map(title => `${title} ${library}`);
    await login(page, "ann");
    await openLibrary(page, library);
    await addForNow(page, library, [first, second].map((title, number) => ({ key: `REL${number}`, type: "book", fields: { title, date: "1888" } })));
    await openRelations(page, first);
    await expect(widget(page, `${PAGE}/empty`)).toBeVisible();

    await widget(page, `${PAGE}/add`).click();
    await find(page, "predicate", "evidence");
    await widget(page, `${WINDOW}/save`).click();
    await expect(widget(page, `${WINDOW}/message`)).toContainText("Please choose");
    await widget(page, `${WINDOW}/search`).fill(second);
    await widget(page, `${WINDOW}/find`).click();
    await widget(page, `${WINDOW}/found`).getByText(second).click();
    await widget(page, `${WINDOW}/qualifiers/add`).click();
    await widget(page, `${WINDOW}/qualifiers/row-0-value`).fill("4");
    await widget(page, `${WINDOW}/qualifiers/add`).click();
    await find(page, "qualifiers/row-1-predicate", "from");
    await widget(page, `${WINDOW}/qualifiers/row-1-value`).fill("1990");
    await widget(page, `${WINDOW}/qualifiers/add`).click();
    await find(page, "qualifiers/row-2-predicate", "until");
    await widget(page, `${WINDOW}/qualifiers/row-2-value`).fill("some day");
    await widget(page, `${WINDOW}/save`).click();
    await expect(widget(page, `${WINDOW}/message`)).toContainText("Please enter dates");
    await widget(page, `${WINDOW}/qualifiers/row-2-value`).fill("1995?");
    await widget(page, `${WINDOW}/save`).click();
    await expect(widget(page, `${PAGE}/heading-0`)).toContainText("cites as evidence");
    await expect(widget(page, `${PAGE}/relation-0/target`)).toHaveText(`(1888): ${second}`);
    await expect(widget(page, `${PAGE}/relation-0/note`)).toHaveText("from 1990 until 1995? · page: 4");

    // The other item shows it too, and leads back
    await widget(page, `${PAGE}/relation-0/target`).click();
    await expect(widget(page, `${PAGE}/incoming-0/target`)).toHaveText(`(1888): ${first}`);
    await expect(widget(page, `${PAGE}/incoming-heading-0`)).toContainText("is cited as evidence by");
    await widget(page, `${PAGE}/incoming-0/target`).click();
    await expect(widget(page, `${EDITOR}/title`)).toContainText(first);

    await widget(page, `${PAGE}/relation-0/edit`).click();
    await expect(widget(page, `${WINDOW}/found`)).toContainText(second);
    await expect(widget(page, `${WINDOW}/qualifiers/row-2-value`)).toHaveValue("1995?");
    await find(page, "predicate", "cito refutes");
    await widget(page, `${WINDOW}/qualifiers/row-2-remove`).click();
    await widget(page, `${WINDOW}/qualifiers/row-1-value`).fill("");
    await widget(page, `${WINDOW}/qualifiers/row-1-predicate`).locator("input").fill("dcterms:creator");
    await widget(page, `${WINDOW}/qualifiers/row-1-value`).fill("https://orcid.org/0000-0002-1825-0097");
    await widget(page, `${WINDOW}/save`).click();
    await expect(widget(page, `${PAGE}/heading-0`)).toContainText("refutes");
    await expect(widget(page, `${PAGE}/relation-0/note`)).toContainText("page: 4 · dcterms:creator: ");
    await widget(page, `${PAGE}/relation-0/remove`).click();
    await expect(widget(page, `${PAGE}/empty`)).toBeVisible();
  });
}

test("relate an item to addresses, texts and entries of authority files", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addForNow(page, "books", [{ key: "RELADDRESS", type: "book", fields: { title: "With addresses" } }]);
  await openRelations(page, "With addresses");

  await widget(page, `${PAGE}/add`).click();
  await select(page, "kind", "iri");
  await widget(page, `${WINDOW}/predicate`).locator("input").fill("cito:likes");
  await widget(page, `${WINDOW}/iri`).fill("no address");
  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${WINDOW}/message`)).toContainText("Please enter a full address");
  await widget(page, `${WINDOW}/iri`).fill("https://example.org/page");
  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${PAGE}/heading-0`)).toContainText("cito:likes");
  await expect(widget(page, `${PAGE}/relation-0/target`)).toHaveText("https://example.org/page");

  // The answers of the authority files are in `web.json` of the plugin `authorities`
  await widget(page, `${PAGE}/add`).click();
  await find(page, "predicate", "dcterms:subject");
  await widget(page, `${WINDOW}/entries`).click();
  const links = "application/workspace/references/authorities";
  await widget(page, `${links}/text`).fill("Carberry");
  await widget(page, `${links}/search`).click();
  await widget(page, `${links}/found-0/add`).click();
  await expect(widget(page, `${links}/linked-0/name`)).toHaveText("Carberry, Josiah");
  await widget(page, `${links}/save`).click();
  await expect(widget(page, `${WINDOW}/entry`)).toContainText("Carberry, Josiah");
  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${PAGE}/heading-1`)).toContainText("has the subject");
  await expect(widget(page, `${PAGE}/relation-1/target`)).toHaveText("Carberry, Josiah");
});

test("a relation can be edited before the names of the other items are known", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const statement = { predicate: "http://purl.org/spar/cito/refutes", kind: "item", object: "LATE1" };
  // The other item first, so that the relation leads to it
  await addForNow(page, "books", [
    { key: "LATE1", type: "book", fields: { title: "Late target", date: "1888" } },
    { key: "LATE0", type: "book", fields: { title: "Late source", date: "1888" }, statements: [statement] }
  ]);
  let answer = () => {};
  const waiting = new Promise(resolve => (answer = resolve));
  await page.route("**/items/LATE0/links*", async route => {
    await waiting;
    await route.continue();
  });
  await openRelations(page, "Late source");
  await widget(page, `${PAGE}/relation-0/edit`).click();
  await expect(widget(page, `${WINDOW}/found`)).toContainText("Late target");
  await widget(page, `${WINDOW}/cancel`).click();
  answer();
  await expect(widget(page, `${PAGE}/relation-0/target`)).toHaveText("(1888): Late target");
});

test("changes of two users are both kept", async ({ page, browser }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const text = { predicate: "http://example.org/note", kind: "text" };
  await addForNow(page, "books", [
    { key: "RELTWO", type: "book", fields: { title: "Of two users" }, statements: [{ ...text, object: "old" }] }
  ]);
  await openRelations(page, "Of two users");
  await widget(page, `${PAGE}/relation-0/edit`).click();
  await widget(page, `${WINDOW}/text`).fill("new");

  const context = await browser.newContext();
  const other = await context.newPage();
  await login(other, "carl");
  const url = "/api/v1/plugins/references/libraries/books/items";
  const { version, statements } = await (await other.request.get(`${url}/RELTWO`)).json();
  await addItems(other, "books", [{ key: "RELTWO", version, statements: [...statements, { ...text, object: "of Carl" }] }]);
  await expect(widget(page, `${PAGE}/relation-1/target`)).toHaveText("of Carl");

  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${PAGE}/relation-1/target`)).toHaveText("new");
  await expect(widget(page, `${PAGE}/relation-0/target`)).toHaveText("of Carl");
  await context.close();
});

test("drag an item to the page, and look at it without the right to edit", async ({ page, browser }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const items = ["Drop here", "Dragged"].map(title => ({ key: `REL${title.length}`, type: "book", fields: { title: `${title} on relations` } }));
  await addForNow(page, "books", items);
  await openRelations(page, "Drop here on relations");
  const target = widget(page, PAGE);
  await drag(page, row(page, "Dragged on relations"), target, () => expectDropTarget(page, target, "alias"));
  await expect(widget(page, `${WINDOW}/found`)).toContainText("Dragged on relations");
  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${PAGE}/heading-0`)).toContainText("is related to");
  await expect(widget(page, `${PAGE}/relation-0/target`)).toHaveText("Dragged on relations");

  const context = await browser.newContext();
  const viewer = await context.newPage();
  await login(viewer, "bob");
  await openLibrary(viewer, "books");
  await row(viewer, "Drop here on relations").click();
  await widget(viewer, `${EDITOR}/toolbar/relations`).click();
  await expect(widget(viewer, `${PAGE}/relation-0/target`)).toHaveText("Dragged on relations");
  await expect(widget(viewer, `${PAGE}/add`)).toBeHidden();
  await expect(widget(viewer, `${PAGE}/relation-0/remove`)).toHaveCount(0);
  await context.close();
});

test("edit relations in a browser window", async ({ page }) => {
  await login(page, "ann");
  const statements = [{ predicate: "http://purl.org/dc/terms/relation", kind: "iri", object: "https://example.org/page" }];
  await addForNow(page, "books", [{ key: "RELWIND2", type: "book", fields: { title: "Relations in a window" }, statements }]);
  await openLibrary(page, "books");
  await openRelations(page, "Relations in a window");
  const popup = await detachEditorPage(page, "relations");
  await expect(widget(popup, `${PAGE}/relation-0/target`)).toHaveText("https://example.org/page");
  await widget(popup, `${PAGE}/relation-0/edit`).click();
  await expect(widget(popup, `${WINDOW}/save`)).toBeVisible();
  // If the browser window is closed meanwhile, the question goes on in the main window
  await popup.close();
  await expect(widget(page, `${WINDOW}/save`)).toBeVisible();
  await widget(page, `${WINDOW}/cancel`).click();
  await expect(widget(page, `${PAGE}/relation-0/target`)).toBeVisible();
});

test("find a kind of relation", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addForNow(page, "books", [{ key: "RELFIND", type: "book", fields: { title: "Finds a kind" } }]);
  await openRelations(page, "Finds a kind");
  await widget(page, `${PAGE}/add`).click();
  const field = widget(page, `${WINDOW}/predicate`);
  const input = field.locator("input");
  const entry = text => page.locator('[role="option"]:visible').filter({ hasText: text });
  await expect(input).toHaveValue("is related to");
  await expect(field).toContainText("DC");

  // The first text is selected, so typing replaces it
  await page.keyboard.type("translat");
  await expect(entry("Schema.org")).toHaveCount(2);
  await expect(entry("cites")).toHaveCount(0);
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(input).toHaveValue("is translated as");
  await expect(field).toContainText("Schema.org");

  await input.fill("refut");
  await page.keyboard.press("Escape");
  await expect(input).toHaveValue("is translated as");
  await expect(field).toBeVisible();

  await input.fill("cito");
  await entry("cites as evidence").click();
  await expect(input).toHaveValue("cites as evidence");
  await expect(field).toContainText("CiTO");

  await input.fill("something else");
  await expect(page.locator('[role="option"]:visible')).toHaveCount(0);
  await widget(page, `${WINDOW}/save`).click();
  await expect(widget(page, `${WINDOW}/message`)).toContainText("Please choose a kind of relation");
});
