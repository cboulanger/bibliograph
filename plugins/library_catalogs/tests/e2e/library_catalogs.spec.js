import { expect, test } from "@playwright/test";
import { choose, login, openTab, widget } from "../../../../tests/e2e/helpers.js";

const ADMIN = "application/toolbar/admin";
const PLUGINS = `${ADMIN}/access_admin-plugins/window/plugins`;
const LIST = `${PLUGINS}/details/settings/form/setting-catalogs`;
const DIALOG = `${LIST}/dialog`;
const FIELD = `${DIALOG}/field-`;

/**
 * The names of the catalogues in which users can search
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<string[]>}
 */
async function catalogues(page) {
  const sources = await (await page.request.get("/api/v1/plugins/sources/sources")).json();
  return sources.filter(({ id }) => id.startsWith("library_catalogs-")).map(({ label }) => label);
}

// The answers of the servers are in `../web.json`
test("add, change, switch off and remove a catalogue", async ({ page }) => {
  /** @type {string[]} */
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-plugins");
  await widget(page, `${PLUGINS}/search`).fill("K10plus");
  await widget(page, `${PLUGINS}/list`).getByText("Library catalogues").click();
  await openTab(page, `${PLUGINS}/details/tabs/settings`);
  await expect(widget(page, `${LIST}/enabled-k10plus`)).toBeVisible();
  await expect(widget(page, `${LIST}/edit-k10plus`)).toHaveCount(0);
  await expect(widget(page, `${PLUGINS}/details/settings/form/save`)).toHaveCount(0);
  await expect(widget(page, `${PLUGINS}/details/footer`)).toBeHidden();

  // A server without MARC 21 cannot be added
  await widget(page, `${LIST}/add`).click();
  await expect(widget(page, `${DIALOG}/save`)).toHaveCount(0);
  await widget(page, `${FIELD}address/text`).fill("https://other.example.org/sru");
  await widget(page, `${DIALOG}/look-up`).click();
  await expect(widget(page, `${DIALOG}/message`)).toContainText("only Dublin Core");
  await expect(widget(page, `${DIALOG}/save`)).toHaveCount(0);

  // The look-up fills in the fields
  await widget(page, `${FIELD}address/text`).fill("https://catalogue.example.org/sru?version=1.1&operation=explain");
  await widget(page, `${FIELD}address/text`).press("Enter");
  await expect(widget(page, `${DIALOG}/message`)).toContainText("Example Library answers");
  await expect(widget(page, `${FIELD}address/text`)).toHaveValue("https://catalogue.example.org/sru");
  await expect(widget(page, `${FIELD}name/text`)).toHaveValue("Example Library");
  await expect(widget(page, `${FIELD}words/button`)).toContainText("All fields x.all");

  // Another search field, found by a part of its name, and then a condition of one's own
  const list = `${FIELD}words/popup/list`;
  await widget(page, `${FIELD}words/button`).click();
  await widget(page, `${FIELD}words/popup/filter`).fill("149");
  await expect(widget(page, list)).not.toContainText("Other 001");
  await widget(page, list).getByText("Other 149").click();
  await expect(widget(page, `${FIELD}words/button`)).toContainText("x.other149");
  await widget(page, `${FIELD}words/button`).click();
  await widget(page, `${FIELD}words/popup/filter`).fill("nothing like this");
  await expect(widget(page, `${FIELD}words/popup/own`)).toBeVisible();
  await widget(page, `${FIELD}words/popup/filter`).press("Enter");
  await widget(page, `${FIELD}words/text`).fill("x.all=word");

  // The trial tells what is wrong, and then shows titles
  await widget(page, `${DIALOG}/trial`).fill("faust");
  await widget(page, `${DIALOG}/try`).click();
  await expect(widget(page, `${DIALOG}/result`)).toContainText("The condition needs {word}");
  await widget(page, `${FIELD}words/text`).fill('x.all="{word}"');
  await widget(page, `${DIALOG}/trial`).press("Enter");
  await expect(widget(page, `${DIALOG}/result`)).toContainText("1,550 found, the first 2:");
  await expect(widget(page, `${DIALOG}/result`)).toContainText("Faust <b>");
  await widget(page, `${FIELD}page/text`).fill("https://catalogue.example.org/title/990011?view=full");
  await expect(widget(page, `${FIELD}page/text`)).toHaveValue("https://catalogue.example.org/title/{id}?view=full");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/dialog.png` });

  // Something required is missing
  await widget(page, `${FIELD}name/text`).fill("");
  await widget(page, `${DIALOG}/save`).click();
  await expect(widget(page, `${DIALOG}/problem`)).toContainText("Please fill in: Name");
  await widget(page, `${FIELD}name/text`).fill("Käthes Katalog");
  await widget(page, `${DIALOG}/save`).click();
  await expect(widget(page, `${LIST}/enabled-kathes-katalog`)).toBeVisible();
  await expect(widget(page, `${DIALOG}/save`)).toHaveCount(0);
  expect(await catalogues(page)).toContain("Käthes Katalog");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/list.png` });

  // Change the name
  await widget(page, `${LIST}/edit-kathes-katalog`).click();
  await widget(page, `${FIELD}name/text`).fill("Another catalogue");
  await widget(page, `${DIALOG}/look-up`).click();
  await expect(widget(page, `${FIELD}isbn/button`)).toContainText("Number x.isbn");
  await expect(widget(page, `${FIELD}name/text`)).toHaveValue("Another catalogue");
  await widget(page, `${DIALOG}/save`).click();
  await expect.poll(() => catalogues(page)).toContain("Another catalogue");

  // Switch it off, remove it, and bring it back as it was
  await widget(page, `${LIST}/enabled-kathes-katalog`).click();
  await expect.poll(() => catalogues(page)).not.toContain("Another catalogue");
  await widget(page, `${LIST}/remove-kathes-katalog`).click();
  await expect(widget(page, `${LIST}/removed/message`)).toContainText("“Another catalogue” was removed.");
  await widget(page, `${LIST}/undo`).click();
  await expect(widget(page, `${LIST}/undo`)).toBeHidden();
  await widget(page, `${LIST}/enabled-kathes-katalog`).click();
  await expect.poll(() => catalogues(page)).toContain("Another catalogue");

  // The list is the same after it was loaded again
  await page.reload();
  await choose(page, ADMIN, "access_admin-plugins");
  await widget(page, `${PLUGINS}/search`).fill("K10plus");
  await widget(page, `${PLUGINS}/list`).getByText("Library catalogues").click();
  await openTab(page, `${PLUGINS}/details/tabs/settings`);
  await widget(page, `${LIST}/remove-kathes-katalog`).click();
  await expect(widget(page, `${LIST}/enabled-kathes-katalog`)).toHaveCount(0);
  await expect.poll(() => catalogues(page)).not.toContain("Another catalogue");
  expect(errors).toEqual([]);
});
