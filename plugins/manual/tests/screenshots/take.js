import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";
import { chooseItemAction, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const LIBRARY = "books";
const FOLDERS = `/api/v1/plugins/folders/libraries/${LIBRARY}`;

/** Title, year, publisher, place, family name, given name and folder */
const BOOKS = [
  ["The Printing Press as an Agent of Change", "1979", "Cambridge University Press", "Cambridge", "Eisenstein", "Elizabeth L.", "Printing"],
  ["The Coming of the Book", "1976", "NLB", "London", "Febvre", "Lucien", "Printing"],
  ["Orality and Literacy", "1982", "Methuen", "London", "Ong", "Walter J.", "Reading"],
  ["The Cheese and the Worms", "1980", "Johns Hopkins University Press", "Baltimore", "Ginzburg", "Carlo", "Reading"],
  ["The Great Cat Massacre", "1984", "Basic Books", "New York", "Darnton", "Robert", "Reading"],
  ["The Return of Martin Guerre", "1983", "Harvard University Press", "Cambridge, Mass.", "Davis", "Natalie Zemon", null],
  ["The Making of the English Working Class", "1963", "Gollancz", "London", "Thompson", "E. P.", null]
];

/**
 * @param {import("@playwright/test").Page} page
 * @param {string} name of the file
 * @returns {Promise<void>}
 */
async function take(page, name) {
  await page.mouse.move(0, 0);
  // Animations, and tooltips that disappear
  await page.waitForTimeout(700);
  await page.screenshot({ path: fileURLToPath(new URL(`../../../../docs/user-manual/images/${name}.png`, import.meta.url)) });
}

test("screenshots of the manual", async ({ page }) => {
  test.setTimeout(120_000);
  await login(page, "ann");
  const items = BOOKS.map(([title, date, publisher, place, family, given]) => ({
    type: "book",
    fields: { title, date, publisher, place },
    creators: [{ role: "author", family, given }],
    tags: ["reading list"]
  }));
  const post = async (address, data) => {
    const response = await page.request.post(address, { data });
    expect(response.status()).toBe(200);
    return response.json();
  };
  const stored = await post(`/api/v1/plugins/references/libraries/${LIBRARY}/items`, items);
  for (const name of ["Printing", "Reading"]) {
    const [{ current: folder }] = await post(`${FOLDERS}/folders`, [{ name }]);
    const keys = stored.filter((_, index) => BOOKS[index].at(-1) === name).map(({ key }) => key);
    await post(`${FOLDERS}/membership`, { items: keys, add: [folder.key] });
  }
  await page.reload();
  await openLibrary(page, LIBRARY);
  await row(page, "Orality and Literacy").click();
  await expect(widget(page, `${EDITOR}/title`)).toContainText("Orality and Literacy");
  await take(page, "window");

  await chooseItemAction(page, "citations");
  const cite = "application/workspace/references/citations";
  await expect(widget(page, `${cite}/bibliography`)).toContainText("Ong");
  await take(page, "citing");
  await widget(page, `${cite}/close`).click();

  const services = "application/toolbar/references-import";
  await widget(page, `${services}/button`).click();
  const search = `${services}/sources/window`;
  await widget(page, `${search}/source`).click();
  await page.getByText("Crossref", { exact: true }).last().click();
  await widget(page, `${search}/text`).fill("matthew effect science");
  await widget(page, `${search}/text`).press("Enter");
  await widget(page, `${search}/table`).getByText("Science", { exact: true }).click();
  await take(page, "other-services");
});
