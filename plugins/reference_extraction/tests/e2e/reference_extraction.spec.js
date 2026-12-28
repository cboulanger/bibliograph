import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, widget } from "../../../../tests/e2e/helpers.js";

const URL = "/api/v1/plugins/references/libraries/books";
const CITING = `${EDITOR}/citation_links-citing`;
const BUTTON = `${CITING}/reference_extraction/button`;
const DETAILS = `${CITING}/reference_extraction-details`;
const TEXT = "This article has a text layer, and the text is long enough, so that nobody takes the document for a scanned one. ";

/**
 * Writes a PDF in which the simulated service finds references, see tests/plugins/simulated_extractor
 *
 * @param {import("@playwright/test").TestInfo} info
 * @param {string} name
 * @param {string} text
 * @returns {string} path of the file
 */
function pdf(info, name, text) {
  const path = info.outputPath(name);
  const code = "import sys; from bibliograph.testing import simple_pdf; sys.stdout.buffer.write(simple_pdf(sys.argv[1]))";
  const env = { ...process.env, PYTHONPATH: "server" };
  writeFileSync(path, execFileSync("uv", ["run", "python", "-c", code, text], { env }));
  return path;
}

/**
 * Starts the service with a file from the computer
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} path
 * @param {boolean} [hasPdf] whether the item has a PDF already
 * @returns {Promise<void>}
 */
async function extract(page, path, hasPdf = false) {
  const chooser = page.waitForEvent("filechooser");
  await widget(page, BUTTON).click();
  if (hasPdf) {
    await widget(page, `${BUTTON}/computer`).click();
  }
  await widget(page, `${BUTTON}${hasPdf ? "/computer" : ""}/simulated_extractor`).click();
  await (await chooser).setFiles(path);
}

test("extract references from a PDF and add some of them", async ({ page }, info) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const author = family => [{ role: "author", family, given: "" }];
  await addItems(page, "books", [
    { key: "XCITING", type: "book", fields: { title: "Reflexive law", date: "1983" }, creators: author("Teubner") },
    { key: "XHART", type: "book", fields: { title: "The concept of law!", date: "1961" }, creators: author("Hart") },
    {
      key: "XWEBER",
      type: "journalArticle",
      fields: { title: "Economy", date: "1922", DOI: "10.5555/xweber" },
      creators: author("Weber")
    }
  ]);
  await page.evaluate(async () => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.select, ["XCITING"]);
  });
  await widget(page, `${EDITOR}/toolbar/citation_links-citing`).click();

  const references =
    "##Ehrlich|1913|Grundlegung der Soziologie||3##Weber|1922|Wirtschaft|10.5555/xweber|4##Hart|1961|The Concept of Law||5";
  await extract(page, pdf(info, "article.pdf", TEXT + references));
  const table = widget(page, `${CITING}/table`);
  await expect(table.getByText("Grundlegung der Soziologie")).toBeVisible();
  await expect(widget(page, `${CITING}/filters/all`)).toContainText("All 3");
  await expect(widget(page, `${CITING}/filters/present`)).toContainText("In the library 2");
  const add = widget(page, `${CITING}/reference_extraction-actions/submit`);
  await expect(add).toContainText("(1)"); // What is in the library already

  // The user decides about a similar item
  await table.getByText("The Concept of Law").click();
  await expect(widget(page, `${DETAILS}/text`)).toContainText("Hart, The Concept of Law (1961)");
  await expect(widget(page, `${DETAILS}/similar`)).toContainText("The concept of law!");
  await widget(page, `${DETAILS}/same`).click();
  await expect(table.getByText("Perhaps in the library")).toHaveCount(0);
  await expect(add).toContainText("(2)");

  await widget(page, `${CITING}/filters/missing`).click();
  await expect(table.getByText("Economy")).toHaveCount(0);
  await widget(page, `${CITING}/filters/tickAll`).click();
  await expect(add).toContainText("(3)");
  await add.click();
  await expect(widget(page, `${CITING}/reference_extraction-actions/message`)).toContainText("New items: 1. New relations: 3.");
  await widget(page, `${CITING}/filters/linked`).click();
  await expect(widget(page, `${CITING}/filters/linked`)).toContainText("Linked 3");
  await expect(table.getByText("Grundlegung der Soziologie")).toBeVisible();
  await expect(add).toContainText("(0)");

  // The PDF is attached now, and the user can stop the service
  await extract(page, pdf(info, "long.pdf", `${TEXT}WAIT`), true);
  const cancel = widget(page, `${CITING}/reference_extraction/cancel`);
  await expect(widget(page, `${CITING}/reference_extraction/progress`)).toContainText("1 of 2");
  await cancel.click();
  await expect(cancel).toBeHidden();
  await expect(widget(page, BUTTON)).toBeEnabled();
});

// The answers are in `web.json` of openalex and crossref. The catalogues do not answer
test("look up references in databases", async ({ page }, info) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Teubner", given: "" }];
  await addItems(page, "books", [{ key: "XRECORDS", type: "book", fields: { title: "Quitte records", date: "1983" }, creators }]);
  await page.evaluate(async () => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.plugins.references.api.actions.select, ["XRECORDS"]);
  });
  await widget(page, `${EDITOR}/toolbar/citation_links-citing`).click();
  const references = "##Carberry|2008|The first finding|10.1000/first|1##Carberry|1950|The first finding||2##|1900|Nobody||3";
  await extract(page, pdf(info, "records.pdf", TEXT + references));
  const table = widget(page, `${CITING}/table`);
  const actions = `${CITING}/reference_extraction-actions`;
  await expect(table.getByText("1950")).toBeVisible();
  await expect(widget(page, `${CITING}/filters/suggested`)).toBeHidden();

  await widget(page, `${actions}/search`).click();
  await expect(widget(page, `${actions}/message`)).toContainText("Records found: 1, suggestions to decide about: 1", { timeout: 30_000 });
  await expect(widget(page, `${actions}/cancel`)).toBeHidden();
  await expect(table.getByText("OpenAlex")).toBeVisible();
  await widget(page, `${CITING}/filters/suggested`).click();
  await expect(table.getByText("2008")).toHaveCount(0);
  await table.getByText("1950").click();
  const record = `${DETAILS}/record`;
  await expect(widget(page, `${record}/suggestion-0`)).toContainText("another edition");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/suggestions.png` });
  await widget(page, `${record}/none`).click();
  await expect(widget(page, `${CITING}/message`)).toHaveText("Nothing found");

  await widget(page, `${CITING}/filters/all`).click();
  await table.getByText("OpenAlex").click();
  await expect(widget(page, `${record}/status`)).toContainText("The data is from: OpenAlex");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/found.png` });
  await widget(page, `${record}/undo`).click();
  await expect(table.getByText("OpenAlex")).toHaveCount(0);
});

test.afterEach(async ({ page }) => {
  const found = await (await page.request.get(`${URL}/items?limit=200`)).json();
  const wanted = found.items.filter(({ key, title }) => key.startsWith("X") || title.startsWith("Grundlegung der Soz"));
  await page.request.post(`${URL}/deleted-items`, {
    data: Object.fromEntries(wanted.map(({ key, version }) => [key, version]))
  });
});
