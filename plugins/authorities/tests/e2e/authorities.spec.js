import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const LINKS = "application/workspace/references/authorities";
const PERSON = `${EDITOR}/main/creators`;
const JOURNAL = "field-publicationTitle";

// The answers are in `web.json`. The tests of `gnd` run at the same time in the same library, and look for the persons
const ROR = "https://ror.org/05gq02987";

test("link a person with a new entry of the library, and rename it", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Nobody", given: "N." }];
  await addItems(page, "books", [{ type: "book", fields: { title: "By nobody" }, creators }]);
  await row(page, "By nobody").click();
  await widget(page, `${PERSON}/links-0`).click();
  await widget(page, `${LINKS}/create`).click();
  await widget(page, "application/dialog/input").fill("Nobody, Nick");
  await widget(page, "application/dialog/ok").click();
  await widget(page, `${LINKS}/save`).click();
  await expect(widget(page, `${PERSON}/linked-0/name`)).toHaveText("Nobody, Nick");
  await expect(widget(page, `${PERSON}/linked-0/file-0`)).toContainText("This library");

  await widget(page, `${PERSON}/links-0`).click();
  await widget(page, `${LINKS}/linked-0/rename`).click();
  await widget(page, "application/dialog/input").fill("Nobody, Nora");
  await widget(page, "application/dialog/ok").click();
  await expect(row(page, "Nobody, Nick")).toBeVisible();
  await widget(page, `${LINKS}/save`).click();
  await expect(row(page, "Nobody, Nora")).toBeVisible();
  await expect(widget(page, `${PERSON}/linked-0/name`)).toHaveText("Nobody, Nora");

  // All items with this entry
  await widget(page, `${PERSON}/links-0`).click();
  await widget(page, `${LINKS}/items`).click();
  await expect(row(page, "By nobody")).toBeVisible();
  await expect(widget(page, "application/workspace/references/list/table").getByText(/By nobody|Psychoceramics|With a/)).toHaveCount(1);
});

test("link a journal", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "journalArticle", fields: { title: "Without a journal" } }]);
  await row(page, "Without a journal").click();
  await widget(page, `${EDITOR}/main/links-${JOURNAL}`).click();
  await widget(page, `${LINKS}/text`).fill("findings");
  await widget(page, `${LINKS}/text`).press("Enter");
  await expect(widget(page, `${LINKS}/found-0`)).toBeVisible();
  const found = await page.evaluate(id => {
    const list = window.qx.core.Id.getQxObject(id);
    return [0, 1, 2].findIndex(index => list.getQxObject(`found-${index}/name`).getValue() === "Journal of Findings");
  }, LINKS);
  await widget(page, `${LINKS}/found-${found}/add`).click();
  await widget(page, `${LINKS}/save`).click();
  await expect(widget(page, `${EDITOR}/main/linked-${JOURNAL}/name`)).toHaveText("Journal of Findings");
  await expect(widget(page, `${EDITOR}/main/${JOURNAL}`)).toBeHidden();

  // The empty printed name was filled in, and stays when the link is removed
  await widget(page, `${EDITOR}/main/links-${JOURNAL}`).click();
  await expect(widget(page, `${LINKS}/printed-0`)).toHaveValue("Journal of Findings");
  await widget(page, `${LINKS}/linked-0/remove`).click();
  await widget(page, `${LINKS}/save`).click();
  await expect(widget(page, `${EDITOR}/main/${JOURNAL}`)).toHaveValue("Journal of Findings");
  await expect(widget(page, `${EDITOR}/main/linked-${JOURNAL}`)).toBeHidden();
});

test("link an archive, and choose among the files for licenses", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const fields = { title: "Kept in an archive", archive: "Brown", rights: "CC BY 4.0" };
  await addItems(page, "books", [{ type: "manuscript", fields }]);
  await row(page, "Kept in an archive").click();
  await widget(page, `${EDITOR}/main/links-field-archive`).click();
  await widget(page, `${LINKS}/source`).click();
  await page.getByText("ROR", { exact: true }).last().click();
  await widget(page, `${LINKS}/found-0/add`).click();
  await expect(widget(page, `${LINKS}/linked-0/address`)).toHaveText(ROR);
  await widget(page, `${LINKS}/save`).click();
  await expect(widget(page, `${EDITOR}/main/linked-field-archive/name`)).toHaveText("Brown University");
  await expect(widget(page, `${EDITOR}/main/linked-field-archive/file-0`)).toContainText("ROR");

  await widget(page, `${EDITOR}/main/links-field-rights`).click();
  await expect(widget(page, `${LINKS}/text`)).toHaveValue("CC BY 4.0");
  const files = await page.evaluate(id => window.qx.core.Id.getQxObject(id).getChildren().map(file => file.getModel()), `${LINKS}/source`);
  expect(files).toEqual(["wikidata", "library"]);
});

test("enter several catalogs with call numbers, and link them", async ({ page }) => {
  const HOLDINGS = `${EDITOR}/main/holdings`;
  const DIALOG = `${EDITOR}/holdings`;
  const button = async id => page.evaluate(name => window.qx.core.Id.getQxObject(name).execute(), id);
  await login(page, "ann");
  await openLibrary(page, "books");
  const fields = { title: "In two catalogs", libraryCatalog: "Catalog", callNumber: "A 1" };
  await addItems(page, "books", [{ key: "HOLDINGS", type: "book", fields }]);
  await row(page, "In two catalogs").click();
  await expect(widget(page, `${EDITOR}/main/field-libraryCatalog`)).toHaveValue("Catalog");
  await expect(widget(page, `${EDITOR}/main/field-callNumber`)).toHaveValue("A 1");

  // The fields become the first entry
  await widget(page, `${HOLDINGS}/edit`).click();
  await expect(widget(page, `${DIALOG}/row-0/name`)).toHaveValue("Catalog");
  await expect(widget(page, `${DIALOG}/row-0/call-number`)).toHaveValue("A 1");
  await widget(page, `${DIALOG}/row-0/links`).click();
  await widget(page, `${LINKS}/source`).click();
  await page.getByText("Wikidata", { exact: true }).last().click();
  await widget(page, `${LINKS}/found-0/add`).click();
  // There is only one link, so the new entry replaces the one before
  await widget(page, `${LINKS}/create`).click();
  await widget(page, "application/dialog/input").fill("Union catalog");
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${LINKS}/linked-0/name`)).toHaveText("Union catalog");
  await expect(widget(page, `${LINKS}/linked-1`)).toHaveCount(0);
  await widget(page, `${LINKS}/save`).click();
  await expect(widget(page, `${DIALOG}/row-0/linked/name`)).toHaveText("Union catalog");

  await button(`${DIALOG}/add`);
  await widget(page, `${DIALOG}/row-1/call-number`).fill("B 2");
  await button(`${DIALOG}/save`);
  await expect(widget(page, `${DIALOG}/problem`)).toContainText("B 2");
  await widget(page, `${DIALOG}/row-1/name`).fill("Attic");
  await button(`${DIALOG}/save`);
  await expect(widget(page, `${HOLDINGS}/linked-0/name`)).toHaveText("Union catalog");
  await expect(widget(page, `${HOLDINGS}/linked-0/file-0`)).toContainText("This library");
  await expect(widget(page, `${HOLDINGS}/call-number-1`)).toHaveText("B 2");
  await expect(widget(page, `${EDITOR}/main/field-callNumber`)).toBeHidden();
  const load = () => page.evaluate(async () => (await fetch("/api/v1/plugins/references/libraries/books/items/HOLDINGS")).json());
  await expect.poll(async () => (await load()).statements.length).toBe(2);
  const { fields: stored, statements } = await load();
  expect([stored.libraryCatalog, stored.callNumber]).toEqual(["Union catalog", "A 1"]);
  expect(statements.map(({ kind, qualifiers }) => [kind, ...qualifiers.map(({ object }) => object)])).toEqual([
    ["iri", "Union catalog", "A 1"],
    ["text", "B 2"]
  ]);

  // Without entries, the empty fields come back
  await widget(page, `${HOLDINGS}/edit`).click();
  await widget(page, `${DIALOG}/row-0/remove`).click();
  await widget(page, `${DIALOG}/row-1/remove`).click();
  await button(`${DIALOG}/save`);
  await expect(widget(page, `${EDITOR}/main/field-libraryCatalog`)).toHaveValue("");
  await expect.poll(async () => (await load()).statements.length).toBe(0);
});

test("viewers can look at the links and open entries, but not change them", async ({ page }) => {
  await login(page, "ann");
  const creators = [{ role: "author", family: "Viewed", given: "Only", pids: [ROR] }, { role: "author", family: "Not", given: "Linked" }];
  const fields = { title: "Linked for viewers", publicationTitle: "Some journal" };
  await addItems(page, "books", [{ type: "journalArticle", fields, creators, pids: { publicationTitle: [ROR] } }]);
  await page.context().clearCookies();
  await login(page, "bob");
  await openLibrary(page, "books");
  await row(page, "Linked for viewers").click();
  await page.context().route("https://ror.org/**", route => route.fulfill({ body: "entry" }));
  for (const link of [`${PERSON}/linked-0/file-0`, `${EDITOR}/main/linked-${JOURNAL}/file-0`]) {
    const popup = page.waitForEvent("popup");
    await widget(page, link).click();
    expect((await popup).url()).toBe(ROR);
  }
  const enabled = await page.evaluate(
    ids => ids.map(id => window.qx.core.Id.getQxObject(id).getEnabled()),
    [`${PERSON}/links-0`, `${PERSON}/links-1`, `${PERSON}/family-1`, `${EDITOR}/main/links-${JOURNAL}`]
  );
  expect(enabled).toEqual([true, false, false, true]);
  await widget(page, `${PERSON}/links-0`).click();
  await expect(widget(page, `${LINKS}/linked-0/name`)).toHaveText("Brown University");
  for (const part of ["linked-0/remove", "save", "create", "search", "suggestion-0"]) {
    await expect(widget(page, `${LINKS}/${part}`)).toHaveCount(0);
  }
  await widget(page, `${LINKS}/cancel`).click();
  await expect(widget(page, LINKS)).toHaveCount(0);
});

test("attachments stay when the authority files are known only later", async ({ page }) => {
  /** @type {() => void} */
  let answer;
  const asked = new Promise(resolve => {
    answer = resolve;
  });
  await page.route("**/api/v1/plugins/authorities/sources", async route => {
    await asked;
    await route.continue();
  });
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [
    { key: "LATEFILES", type: "book", fields: { title: "Authority files come late" }, creators: [{ role: "author", family: "Late", given: "Ann" }] },
    { type: "attachment", parent: "LATEFILES", fields: { title: "Link", url: "https://example.org/" } }
  ]);
  await row(page, "Authority files come late").click();
  await expect(widget(page, `${EDITOR}/toolbar/attachments`)).toHaveText("Attachments (1)");
  await expect(widget(page, `${PERSON}/links-0`)).toBeHidden();
  answer();
  await expect(widget(page, `${PERSON}/links-0`)).toBeVisible();
  await expect(widget(page, `${PERSON}/family-0`)).toHaveValue("Late");
  await expect(widget(page, `${EDITOR}/toolbar/attachments`)).toHaveText("Attachments (1)");
  await widget(page, `${EDITOR}/toolbar/attachments`).click();
  await expect(widget(page, `${EDITOR}/attachments/list/item-0`)).toContainText("Link");
});
