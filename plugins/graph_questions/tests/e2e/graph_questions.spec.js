import { expect, test } from "@playwright/test";
import { addItems, choose, login, openLibrary, widget } from "../../../../tests/e2e/helpers.js";
import { startService } from "../../../inference/tests/e2e/service.js";

const WINDOW = "application/toolbar/references-query/graph/window";
const ITEM = { key: "ASKED", type: "book", fields: { title: "Found by a question" } };
const GOOD = "# Books with this title\nSELECT ?item { ?item dcterms:title 'Found by a question' }";
const WRONG = "# First attempt\nSELECT ?item { ?item }";

test("ask the graph in your own words", async ({ page, browser }) => {
  // The model corrects its query when it hears what is wrong
  const service = await startService(text => (text.includes("first attempt") ? GOOD : WRONG));
  try {
    await login(page, "admin");
    const change = async (method, path, data) => {
      const response = await page.request[method](`/api/v1/plugins/${path}`, { data });
      expect(response.ok(), await response.text()).toBe(true);
    };
    await change("put", "access_admin/plugin-settings/graph", { base: "https://library.example.org" });
    await change("post", "inference/services/endpoints", { values: { name: "Translator", address: service.address } });
    await change("put", "inference/default", { model: "endpoint-translator/small" });
    await change("put", "access_admin/library-settings/books/inference", { allowed: false });

    const context = await browser.newContext();
    const ann = await context.newPage();
    await login(ann, "ann");
    await openLibrary(ann, "books");
    await addItems(ann, "books", [ITEM]);
    await choose(ann, "application/toolbar/references-query", "graph");
    await expect(widget(ann, `${WINDOW}/text`)).toBeVisible();
    await expect(widget(ann, `${WINDOW}/graph_questions`)).toBeHidden();

    await change("put", "access_admin/library-settings/books/inference", { allowed: true });
    await ann.getByText("In your own words").click();
    await widget(ann, `${WINDOW}/graph_questions/question`).fill("Which books are found?");
    await widget(ann, `${WINDOW}/graph_questions/ask`).click();
    await expect(widget(ann, `${WINDOW}/graph_questions/message`)).toContainText("Books with this title");
    await expect(widget(ann, `${WINDOW}/table`).getByText(ITEM.fields.title)).toBeVisible();
    await ann.getByText("SPARQL", { exact: true }).click();
    await expect(widget(ann, `${WINDOW}/text`)).toHaveValue(GOOD);

    const { version } = await (await ann.request.get(`/api/v1/plugins/references/libraries/books/items/${ITEM.key}`)).json();
    await ann.request.post("/api/v1/plugins/references/libraries/books/deleted-items", { data: { [ITEM.key]: version } });
    await context.close();
  } finally {
    await forbidAgain(page);
    await service.stop();
  }
});

/**
 * Other tests expect that language models are not allowed.
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<void>}
 */
async function forbidAgain(page) {
  await page.request.put("/api/v1/plugins/access_admin/library-settings/books/inference", { data: { allowed: false } });
}
