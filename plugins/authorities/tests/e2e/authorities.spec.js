import { expect, test } from "@playwright/test";
import { addItems, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const CHOOSER = "application/workspace/references/authorities";

for (const library of ["books", "remote"]) {
  // The answers are in `web.json`
  test(`link an author in the library “${library}”`, async ({ page }) => {
    await login(page, "ann");
    await openLibrary(page, library);
    const creators = [{ role: "author", family: "Carberry", given: "J. S." }];
    await addItems(page, library, [{ type: "book", fields: { title: "Psychoceramics" }, creators }]);
    await row(page, "Psychoceramics").click();
    await widget(page, `${EDITOR}/main/creators/choose-0`).click();
    await widget(page, `${CHOOSER}/list`).getByText("Brown University").click();
    await widget(page, `${CHOOSER}/link`).click();
    await expect(widget(page, `${EDITOR}/main/creators/link-0`)).toContainText("Carberry, Josiah");
    await expect(row(page, "Carberry, Josiah")).toBeVisible();
    // The printed name stays
    await expect(widget(page, `${EDITOR}/main/creators/given-0`)).toHaveValue("J. S.");

    // Another name for this library only
    await widget(page, `${EDITOR}/main/creators/choose-0`).click();
    await widget(page, `${CHOOSER}/rename`).click();
    await widget(page, "application/dialog/input").fill("Our Josiah");
    await widget(page, "application/dialog/ok").click();
    await expect(row(page, "Our Josiah")).toBeVisible();
    await expect(widget(page, `${EDITOR}/main/creators/link-0`)).toContainText("Our Josiah");

    // A click on the name opens the entry, and keeps the link
    await page.context().route("https://orcid.org/**", route => route.fulfill({ body: "entry" }));
    const popup = page.waitForEvent("popup");
    await widget(page, `${EDITOR}/main/creators/link-0`).click();
    await expect(await popup).toHaveURL("https://orcid.org/0000-0002-1825-0097");
    await expect(widget(page, `${EDITOR}/main/creators/link-0`)).toBeVisible();

    await widget(page, `${EDITOR}/main/creators/unlink-0`).click();
    await expect(row(page, "Carberry, J. S.")).toBeVisible();
    await expect(widget(page, `${EDITOR}/main/creators/link-0`)).toBeHidden();
  });
}

test("link a journal", async ({ page }) => {
  await login(page, "ann");
  await openLibrary(page, "books");
  await addItems(page, "books", [{ type: "journalArticle", fields: { title: "Without a journal" } }]);
  await row(page, "Without a journal").click();
  await widget(page, `${EDITOR}/main/choose-field-publicationTitle`).click();
  await widget(page, `${CHOOSER}/text`).fill("findings");
  await widget(page, `${CHOOSER}/text`).press("Enter");
  await widget(page, `${CHOOSER}/list`).getByText("Journal of Findings").dblclick();
  await expect(widget(page, `${EDITOR}/main/field-publicationTitle`)).toHaveValue("Journal of Findings");
  await expect(widget(page, `${EDITOR}/main/link-field-publicationTitle`)).toContainText("Journal of Findings");

  // Another name for this library only. The printed name stays
  await widget(page, `${EDITOR}/main/choose-field-publicationTitle`).click();
  await widget(page, `${CHOOSER}/rename`).click();
  await widget(page, "application/dialog/input").fill("Our Findings");
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${EDITOR}/main/link-field-publicationTitle`)).toContainText("Our Findings");
  await expect(widget(page, `${EDITOR}/main/field-publicationTitle`)).toHaveValue("Journal of Findings");

  // An ISSN has no page that could be opened
  await widget(page, `${EDITOR}/main/unlink-field-publicationTitle`).click();
  await expect(widget(page, `${EDITOR}/main/link-field-publicationTitle`)).toBeHidden();
});

test("viewers can open linked entries, but not remove the links", async ({ page }) => {
  const address = "https://d-nb.info/gnd/118540238";
  await login(page, "ann");
  const creators = [{ role: "author", family: "Viewed", given: "Only", pid: address }];
  const fields = { title: "Linked for viewers", publicationTitle: "Some journal" };
  await addItems(page, "books", [{ type: "journalArticle", fields, creators, pids: { publicationTitle: address } }]);
  await page.context().clearCookies();
  await login(page, "bob");
  await openLibrary(page, "books");
  await row(page, "Linked for viewers").click();
  await page.context().route("https://d-nb.info/**", route => route.fulfill({ body: "entry" }));
  for (const link of ["creators/link-0", "link-field-publicationTitle"]) {
    const popup = page.waitForEvent("popup");
    await widget(page, `${EDITOR}/main/${link}`).click();
    await expect(await popup).toHaveURL(address);
  }
  const enabled = await page.evaluate(
    ids => ids.map(id => window.qx.core.Id.getQxObject(id).getEnabled()),
    ["creators/unlink-0", "creators/family-0", "unlink-field-publicationTitle"].map(id => `${EDITOR}/main/${id}`)
  );
  expect(enabled).toEqual([false, false, false]);
});
