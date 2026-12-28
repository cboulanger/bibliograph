import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const LINKS = "application/workspace/references/authorities";
const PERSON = `${EDITOR}/main/creators`;
const JOURNAL = "field-publicationTitle";

// The answers are in `web.json`
const ORCID = "https://orcid.org/0000-0002-1825-0097";
const GND = "https://d-nb.info/gnd/118540238";

/**
 * Chooses an authority file in the window
 *
 * @param {import("@playwright/test").Page} page
 * @param {string} name
 * @returns {Promise<void>}
 */
async function chooseFile(page, name) {
  await page.evaluate(
    ([id, label]) => {
      const box = window.qx.core.Id.getQxObject(id);
      box.setSelection([box.getChildren().find(item => item.getLabel() === label)]);
    },
    [`${LINKS}/source`, name]
  );
}

for (const library of ["books", "remote"]) {
  test(`link an author with two authority files in the library “${library}”`, async ({ page }) => {
    await login(page, "ann");
    await openLibrary(page, library);
    const creators = [{ role: "author", family: "Carberry", given: "J. S." }];
    await addItems(page, library, [{ type: "book", fields: { title: "Psychoceramics" }, creators }]);
    await row(page, "Psychoceramics").click();
    await widget(page, `${PERSON}/links-0`).click();
    await expect(widget(page, `${LINKS}/found-0/note`)).toContainText("Brown University");
    await widget(page, `${LINKS}/found-0/add`).click();
    // The window stays open, and has all information about the linked entry
    await expect(widget(page, `${LINKS}/linked-0/name`)).toHaveText("Carberry, Josiah");
    await expect(widget(page, `${LINKS}/linked-0/note`)).toContainText("Brown University");
    await expect(widget(page, `${LINKS}/linked-0/address`)).toHaveText(ORCID);
    await expect(widget(page, `${LINKS}/found-0/add`)).toContainText("Linked");
    await chooseFile(page, "GND");
    await expect(widget(page, `${LINKS}/found-0/note`)).toContainText("Schriftsteller");
    await widget(page, `${LINKS}/found-0/add`).click();
    await expect(widget(page, `${LINKS}/linked-1/name`)).toHaveText("Goethe, Johann Wolfgang von");
    await widget(page, `${LINKS}/save`).click();

    // The linked name replaces the fields
    await expect(widget(page, `${PERSON}/linked-0/name`)).toHaveText("Carberry, Josiah");
    await expect(widget(page, `${PERSON}/linked-0/printed`)).toContainText("Carberry, J. S.");
    await expect(widget(page, `${PERSON}/linked-0/file-0`)).toContainText("ORCID");
    await expect(widget(page, `${PERSON}/linked-0/file-1`)).toContainText("GND");
    await expect(widget(page, `${PERSON}/family-0`)).toBeHidden();
    await expect(widget(page, `${PERSON}/given-0`)).toBeHidden();
    await expect(row(page, "Carberry, Josiah")).toBeVisible();

    // A click on an authority file opens the entry there
    await page.context().route("https://orcid.org/**", route => route.fulfill({ body: "entry" }));
    const popup = page.waitForEvent("popup");
    await widget(page, `${PERSON}/linked-0/file-0`).click();
    expect((await popup).url()).toBe(ORCID);

    // The first entry gives the name. Another printed name is saved together with the order
    await widget(page, `${PERSON}/links-0`).click();
    await widget(page, `${LINKS}/linked-1/up`).click();
    await expect(widget(page, `${LINKS}/linked-0/badge`)).toBeVisible();
    await expect(widget(page, `${LINKS}/linked-1/badge`)).toBeHidden();
    await widget(page, `${LINKS}/printed-1`).fill("J.");
    await widget(page, `${LINKS}/save`).click();
    await expect(row(page, "Goethe, Johann Wolfgang von")).toBeVisible();
    await expect(widget(page, `${PERSON}/linked-0/printed`)).toContainText("Carberry, J.");

    // Without links, the fields come back
    await widget(page, `${PERSON}/links-0`).click();
    await widget(page, `${LINKS}/linked-1/remove`).click();
    await widget(page, `${LINKS}/linked-0/remove`).click();
    await expect(widget(page, `${LINKS}/linked-0`)).toBeHidden();
    await widget(page, `${LINKS}/save`).click();
    await expect(widget(page, `${PERSON}/given-0`)).toHaveValue("J.");
    await expect(widget(page, `${PERSON}/linked-0`)).toBeHidden();
    await expect(row(page, "Carberry, J.")).toBeVisible();
  });
}

test("take over an identifier that a linked entry names", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  const creators = [{ role: "author", family: "Suggested", given: "One", pids: [GND] }];
  await addItems(page, "books", [{ type: "book", fields: { title: "With a suggestion" }, creators }]);
  await row(page, "With a suggestion").click();
  await widget(page, `${PERSON}/links-0`).click();
  await expect(widget(page, `${LINKS}/suggestion-0/address`)).toHaveText(ORCID);
  await expect(widget(page, `${LINKS}/linked-1`)).toBeHidden();
  await widget(page, `${LINKS}/suggestion-0/add`).click();
  await expect(widget(page, `${LINKS}/linked-1/name`)).toHaveText("Carberry, Josiah");
  await expect(widget(page, `${LINKS}/suggestion-0`)).toBeHidden();

  // Nothing is saved without "Save"
  await widget(page, `${LINKS}/cancel`).click();
  await expect(widget(page, `${PERSON}/linked-0/file-0`)).toContainText("GND");
  await expect(widget(page, `${PERSON}/linked-0/file-1`)).toBeHidden();

  await widget(page, `${PERSON}/links-0`).click();
  await widget(page, `${LINKS}/suggestion-0/add`).click();
  await widget(page, `${LINKS}/save`).click();
  await expect(widget(page, `${PERSON}/linked-0/file-1`)).toContainText("ORCID");
});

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

test("viewers can look at the links and open entries, but not change them", async ({ page }) => {
  await login(page, "ann");
  const creators = [{ role: "author", family: "Viewed", given: "Only", pids: [GND] }, { role: "author", family: "Not", given: "Linked" }];
  const fields = { title: "Linked for viewers", publicationTitle: "Some journal" };
  await addItems(page, "books", [{ type: "journalArticle", fields, creators, pids: { publicationTitle: [GND] } }]);
  await page.context().clearCookies();
  await login(page, "bob");
  await openLibrary(page, "books");
  await row(page, "Linked for viewers").click();
  await page.context().route("https://d-nb.info/**", route => route.fulfill({ body: "entry" }));
  for (const link of [`${PERSON}/linked-0/file-0`, `${EDITOR}/main/linked-${JOURNAL}/file-0`]) {
    const popup = page.waitForEvent("popup");
    await widget(page, link).click();
    expect((await popup).url()).toBe(GND);
  }
  const enabled = await page.evaluate(
    ids => ids.map(id => window.qx.core.Id.getQxObject(id).getEnabled()),
    [`${PERSON}/links-0`, `${PERSON}/links-1`, `${PERSON}/family-1`, `${EDITOR}/main/links-${JOURNAL}`]
  );
  expect(enabled).toEqual([true, false, false, true]);
  await widget(page, `${PERSON}/links-0`).click();
  await expect(widget(page, `${LINKS}/linked-0/name`)).toHaveText("Goethe, Johann Wolfgang von");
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
