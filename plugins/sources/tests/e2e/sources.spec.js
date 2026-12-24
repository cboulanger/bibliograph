import { expect, test } from "@playwright/test";
import { login, openLibrary, openPage, row, widget } from "../../../../tests/e2e/helpers.js";

const PAGE = "application/workspace/sources";

for (const library of ["books", "remote"]) {
  // The answers are in `plugins/crossref/tests/web.json`
  test(`find an article in Crossref and add it to the library “${library}”`, async ({ page }) => {
    await login(page, "ann");
    await openLibrary(page, library);
    await openPage(page, "sources");
    await widget(page, `${PAGE}/source`).click();
    await page.getByText("Crossref", { exact: true }).last().click();
    await widget(page, `${PAGE}/text`).fill("findings");
    await widget(page, `${PAGE}/text`).press("Enter");
    await expect(widget(page, `${PAGE}/summary`)).toContainText("2 items were found");
    await widget(page, `${PAGE}/table`).getByText("Journal of Findings").click();
    await widget(page, `${PAGE}/import`).click();
    await expect(widget(page, "application/dialog/message")).toContainText("1 items were added");
    await widget(page, "application/dialog/ok").click();
    await openPage(page, "references");
    await expect(row(page, "Journal of Findings").first()).toBeVisible();
  });
}
