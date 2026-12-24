import { expect, test } from "@playwright/test";
import { addItems, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const EDITOR = "application/workspace/references/editor";
const CHOOSER = "application/workspace/references/authorities";

for (const library of ["books", "remote"]) {
  // The answers are in `web.json`
  test(`link an author in the library “${library}”`, async ({ page }) => {
    await login(page, "ann");
    await openLibrary(page, library);
    const creators = [{ role: "author", family: "Carberry", given: "J. S." }];
    await addItems(page, library, [{ type: "book", fields: { title: "Psychoceramics" }, creators }]);
    await row(page, "Psychoceramics").click();
    await widget(page, `${EDITOR}/creators/choose-0`).click();
    await widget(page, `${CHOOSER}/list`).getByText("Brown University").click();
    await widget(page, `${CHOOSER}/link`).click();
    await expect(widget(page, `${EDITOR}/creators/link-0`)).toContainText("Carberry, Josiah");
    await expect(row(page, "Carberry, Josiah")).toBeVisible();
    // The printed name stays
    await expect(widget(page, `${EDITOR}/creators/given-0`)).toHaveValue("J. S.");

    // Another name for this library only
    await widget(page, `${EDITOR}/creators/choose-0`).click();
    await widget(page, `${CHOOSER}/rename`).click();
    await widget(page, "application/dialog/input").fill("Our Josiah");
    await widget(page, "application/dialog/ok").click();
    await expect(row(page, "Our Josiah")).toBeVisible();

    await widget(page, `${EDITOR}/creators/link-0`).click();
    await expect(row(page, "Carberry, J. S.")).toBeVisible();
  });
}

test("link a journal", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "journalArticle", fields: { title: "Without a journal" } }]);
  await row(page, "Without a journal").click();
  await widget(page, `${EDITOR}/choose-field-publicationTitle`).click();
  await widget(page, `${CHOOSER}/text`).fill("findings");
  await widget(page, `${CHOOSER}/text`).press("Enter");
  await widget(page, `${CHOOSER}/list`).getByText("Journal of Findings").dblclick();
  await expect(widget(page, `${EDITOR}/field-publicationTitle`)).toHaveValue("Journal of Findings");
  await expect(widget(page, `${EDITOR}/link-field-publicationTitle`)).toContainText("Journal of Findings");
});
