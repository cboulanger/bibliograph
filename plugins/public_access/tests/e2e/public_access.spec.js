import { expect, test } from "@playwright/test";
import {
  addItems,
  choose,
  chooseAlternative,
  EDITOR,
  enterCredentials,
  LIST,
  login,
  logout,
  openLibrary,
  ownServer,
  PASSWORD,
  PROJECTS,
  row,
  treeNode,
  widget
} from "../../../../tests/e2e/helpers.js";

const server = ownServer(3, "public_access,url_state");
const READER = `${EDITOR}/main/reader`;
const CITATIONS = "application/workspace/references/citations";
const LOGIN = "application/toolbar/login";
const SETTINGS = "/api/v1/plugins/access_admin";
const ORCID = "https://orcid.org/0000-0002-1825-0097";

test.use({ baseURL: server.baseURL });

test.beforeAll(async ({ playwright }) => {
  await server.start();
  const admin = await playwright.request.newContext({ baseURL: server.baseURL });
  await admin.post("/api/v1/session", { data: { username: "admin", password: PASSWORD } });
  const settings = {
    title: "Library of the institute",
    text: "These are the publications of our institute.\nWelcome!",
    imprint: "https://example.org/imprint"
  };
  expect((await admin.put(`${SETTINGS}/plugin-settings/public_access`, { data: settings })).status()).toBe(204);
  await admin.dispose();
  const mia = await playwright.request.newContext({ baseURL: server.baseURL });
  await mia.post("/api/v1/session", { data: { username: "mia", password: PASSWORD } });
  const pretend = { request: mia };
  await addItems(pretend, "restored", [
    {
      key: "PUBLIC01",
      type: "journalArticle",
      fields: {
        title: "The living law <b>today</b>",
        publicationTitle: "Law & Society",
        date: "2021",
        DOI: "10.1000/living",
        url: "https://example.org/living",
        abstractNote: "What people do.\n\nAnd what they say."
      },
      creators: [{ role: "author", family: "Doe", given: "Jane", pids: [ORCID] }, { role: "author", family: "Roe", given: "Richard" }],
      tags: ["Sociology of law"]
    },
    { type: "note", parent: "PUBLIC01", fields: { note: "Only for members" } }
  ]);
  await addItems(pretend, "books", [{ key: "CLOSED01", type: "book", fields: { title: "Not for everybody" } }]);
  await mia.dispose();
});
test.afterAll(server.stop);

/**
 * @param {import("@playwright/test").Playwright} playwright
 * @returns {Promise<void>}
 */
async function openToEverybody(playwright) {
  const mia = await playwright.request.newContext({ baseURL: server.baseURL });
  await mia.post("/api/v1/session", { data: { username: "mia", password: PASSWORD } });
  expect((await mia.put(`${SETTINGS}/library-settings/restored/public_access`, { data: { open: true } })).status()).toBe(204);
  await mia.dispose();
}

test("without open libraries, there is only the login page", async ({ page }) => {
  await page.goto("/");
  await expect(widget(page, "application/login/submit")).toBeVisible();
  await expect(widget(page, "application/login/leave")).toBeHidden();
});

test("a manager opens a library to everybody", async ({ page, browser }) => {
  await login(page, "mia");
  await choose(page, "application/toolbar/user", "access_admin");
  const window = "application/toolbar/admin/access_admin-access/window";
  await widget(page, `${window}/projects/list`).getByText("Project of Mia").click();
  await widget(page, `${window}/projects/details/settings-restored`).click();
  const form = `${window}/library-settings/details/settings-public_access`;
  await widget(page, `${form}/setting-open`).click();
  const stored = page.waitForResponse(response => response.url().endsWith("/library-settings/restored/public_access"));
  await widget(page, `${form}/save`).click();
  expect((await stored).status()).toBe(204);

  const visitor = await (await browser.newContext({ baseURL: server.baseURL })).newPage();
  await visitor.goto("/");
  await expect(widget(visitor, `${LIST}/table`)).toContainText("Law & Society");
  await visitor.context().close();
});

test.describe("with an open library", () => {
  test.beforeAll(({ playwright }) => openToEverybody(playwright));

  test("a visitor searches, reads, cites and exports", async ({ page }) => {
    const problems = [];
    page.on("response", response => response.status() >= 400 && problems.push(`${response.status()} ${response.url()}`));
    await page.goto("/");
    await expect(widget(page, `${PROJECTS}/public/toggle`)).toContainText("Library of the institute");
    await expect(treeNode(page, "restored")).toBeVisible();
    await expect(widget(page, `${EDITOR}/message`)).toContainText("Welcome!");
    await expect(widget(page, "application/footer/imprint").locator("a")).toHaveAttribute("href", "https://example.org/imprint");
    for (const hidden of ["toolbar/references-new", "toolbar/references-import", "toolbar/library", "toolbar/admin", "toolbar/user", "sidebar/folders/toolbar"]) {
      await expect(widget(page, `application/${hidden}`)).toBeHidden();
    }
    await expect(widget(page, `${LIST}/toolbar/add`)).toBeHidden();

    await widget(page, "application/toolbar/end/search/text").fill("nothing like this");
    await page.keyboard.press("Enter");
    await expect(widget(page, `${LIST}/toolbar/status/number`)).toHaveText("Items: 0");
    await widget(page, "application/toolbar/end/search/text").fill("living");
    await page.keyboard.press("Enter");
    await expect(widget(page, `${LIST}/toolbar/status/number`)).toHaveText("Items: 1");

    await row(page, "The living law <b>today</b>").click();
    await expect(widget(page, `${READER}/title`)).toHaveText("The living law <b>today</b>");
    await expect(widget(page, `${READER}/creator-0/name`)).toHaveText("Carberry, Josiah");
    await expect(widget(page, `${READER}/creator-1`)).toHaveText("Roe, Richard");
    await expect(widget(page, `${READER}/field-DOI`).locator("a")).toHaveAttribute("href", "https://doi.org/10.1000/living");
    await expect(widget(page, `${READER}/field-abstractNote`)).toContainText("And what they say.");
    await expect(widget(page, `${READER}/tags/tag-0`)).toContainText("Sociology of law");
    await expect(widget(page, `${EDITOR}/toolbar/about`)).toBeHidden();
    await expect(widget(page, `${EDITOR}/toolbar/notes`)).toHaveCount(0);

    await chooseAlternative(page, "application/toolbar/citations", "citations-window");
    await expect(widget(page, `${CITATIONS}/references`)).toHaveText("(Doe & Roe, 2021)");
    await widget(page, `${CITATIONS}/close`).click();
    const download = page.waitForEvent("download");
    await chooseAlternative(page, "application/toolbar/import_export", "import_export-bibtex");
    expect((await download).suggestedFilename()).toMatch(/\.bib$/);
    expect(problems).toEqual([]);
  });

  test("logging in keeps the place, and logging out returns to the public libraries", async ({ page }) => {
    await page.goto("/#library=restored&item=PUBLIC01");
    await expect(widget(page, `${READER}/title`)).toBeVisible();
    await widget(page, LOGIN).click();
    await expect(widget(page, "application/window")).toBeHidden();
    await widget(page, "application/login/leave").click();
    await expect(widget(page, `${READER}/title`)).toBeVisible();
    await widget(page, LOGIN).click();
    await enterCredentials(page, "mia", PASSWORD);
    await expect(widget(page, `${EDITOR}/main/field-title`)).toHaveValue("The living law <b>today</b>");
    await expect(widget(page, "application/toolbar/user")).toBeVisible();
    await logout(page);
    await expect(widget(page, LOGIN)).toBeVisible();
    await expect(widget(page, `${LIST}/table`)).toContainText("Law & Society");
  });

  test("a link to a library that is not public leads to the login page", async ({ page }) => {
    await page.goto("/#library=books&item=CLOSED01");
    await expect(widget(page, "application/login/message")).toHaveText("This library is not public. Log in to open it.");
    await enterCredentials(page, "bob", PASSWORD);
    await expect(widget(page, `${READER}/title`)).toHaveText("Not for everybody");

    await page.context().clearCookies();
    await page.goto("about:blank");
    await page.goto("/#library=books&item=CLOSED01");
    await widget(page, "application/login/leave").click();
    await expect(widget(page, `${LIST}/table`)).toContainText("Law & Society");
    await expect(widget(page, "application/dialog")).toHaveCount(0);

    await page.evaluate(() => (window.location.hash = "#login"));
    await expect(widget(page, "application/login/submit")).toBeVisible();
  });

  test("a table that is still loading shows no message on the login page", async ({ page }) => {
    await page.goto("/");
    await expect(widget(page, `${LIST}/table`)).toContainText("Law & Society");
    await page.evaluate(id => (window.tableModel = window.qx.core.Id.getQxObject(id).getTableModel()), `${LIST}/table`);
    await widget(page, LOGIN).click();
    await expect(widget(page, "application/login/submit")).toBeVisible();
    await expect.poll(() => page.evaluate(id => !window.qx.core.Id.getQxObject(id), `${LIST}/table`)).toBe(true);
    // The table itself is gone, so showing the result fails. In reality it asks just before that
    await page.evaluate(() => window.tableModel._loadRowCount().catch(() => {}));
    await expect(widget(page, "application/dialog")).toHaveCount(0);
    await widget(page, "application/login/leave").click();
    await expect(widget(page, LOGIN)).toBeVisible();
  });

  test("members read public libraries of others", async ({ page }) => {
    await page.goto("/#login");
    await enterCredentials(page, "bob", PASSWORD);
    await expect(widget(page, `${PROJECTS}/public/toggle`)).toContainText("Library of the institute");
    await openLibrary(page, "restored");
    await row(page, "The living law <b>today</b>").click();
    await expect(widget(page, `${READER}/title`)).toBeVisible();
    await expect(widget(page, `${EDITOR}/toolbar/locations`)).toBeHidden();
    await expect(widget(page, "application/dialog")).toHaveCount(0);
  });

  test("after the end of a session, the login page appears", async ({ page }) => {
    await page.goto("/#login");
    await enterCredentials(page, "bob", PASSWORD);
    await openLibrary(page, "books");
    await page.context().clearCookies();
    // Something that asks the server. Requests that were still running may have shown the login page already
    await page.evaluate(() => {
      const manager = window.qx.core.Init.getApplication().getManager();
      return manager.call(window.bibliograph.api.actions.openLibrary, "remote").catch(() => {});
    });
    await expect(widget(page, "application/login/submit")).toBeVisible();
    await widget(page, "application/login/leave").click();
    await expect(widget(page, LOGIN)).toBeVisible();
  });
});
