import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const LINKS = "application/workspace/references/authorities";
const PERSON = `${EDITOR}/main/creators`;

// The answers are in `web.json` here and in `authorities`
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
