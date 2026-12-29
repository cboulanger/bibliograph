import { expect, test } from "@playwright/test";
import { chooseAlternative, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const IMPORT = "application/toolbar/references-import";
const WINDOW = `${IMPORT}/sources/window`;

for (const library of ["books", "remote"]) {
  // The answers are in `plugins/crossref/tests/web.json`
  test(`find an article in Crossref and add it to the library “${library}”`, async ({ page }) => {
    await login(page, "ann");
    await openLibrary(page, library);
    await chooseAlternative(page, IMPORT, "sources");
    await widget(page, `${WINDOW}/source`).click();
    await page.getByText("Crossref", { exact: true }).last().click();
    await widget(page, `${WINDOW}/text`).fill("findings");
    await widget(page, `${WINDOW}/text`).press("Enter");
    await expect(widget(page, `${WINDOW}/summary`)).toContainText("2 items were found");
    await widget(page, `${WINDOW}/table`).getByText("Journal of Findings").click();
    await widget(page, `${WINDOW}/import`).click();
    await expect(widget(page, "application/dialog/message")).toContainText("1 items were added");
    await widget(page, "application/dialog/ok").click();
    await page.evaluate(id => window.qx.core.Id.getQxObject(id).close(), WINDOW);
    // The table creates only the rows that fit, and other tests add items to the same library
    await page.evaluate(async search => {
      const manager = window.qx.core.Init.getApplication().getManager();
      await manager.call(window.bibliograph.plugins.references.api.actions.show, { search });
    }, "first finding");
    await expect(row(page, "Journal of Findings").first()).toBeVisible();
  });
}
