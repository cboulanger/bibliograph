import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { chooseAlternative, login, PASSWORD } from "../../../../tests/e2e/helpers.js";

/**
 * A small simulated Word: one paragraph, and ranges as positions in its text. It runs in the browser in place of office.js.
 */
function simulateWord() {
  const word = window.word = { text: "", cursor: 0, actions: {}, xml: "", tracking: "TrackAll", properties: [], place: "MainDoc", shown: 0 };
  class Range {
    constructor(start, end) {
      Object.assign(this, { start, end });
    }
    get text() { return word.text.slice(this.start, this.end); }
    get paragraphs() { return { getFirst: () => new Range(0, word.text.length) }; }
    get parentBody() { return { load() {}, type: word.place }; }
    load() {}
    track() {}
    untrack() {}
    getRange(place) { return place === "Start" ? new Range(this.start, this.start) : new Range(this.end, this.end); }
    expandTo(other) { return new Range(Math.min(this.start, other.start), Math.max(this.end, other.end)); }
    select() { word.cursor = this.end; }
    search(text) {
      const items = [];
      for (let place = this.text.indexOf(text); place >= 0; place = this.text.indexOf(text, place + 1)) {
        items.push(new Range(this.start + place, this.start + place + text.length));
      }
      return { items, load() {} };
    }
    insertOoxml(xml) {
      word.xml = xml;
      const text = new DOMParser().parseFromString(xml, "text/xml").getElementsByTagName("w:t")[0].textContent;
      word.text = word.text.slice(0, this.start) + text + word.text.slice(this.end);
      this.end = this.start + text.length;
      return this;
    }
  }
  const document = {
    load() {},
    getSelection: () => new Range(word.cursor, word.cursor),
    properties: { customProperties: { load() {}, get items() { return word.properties; } } },
    get changeTrackingMode() { return word.tracking; },
    set changeTrackingMode(mode) { word.tracking = mode; }
  };
  window.Word = { run: (first, second) => (second ?? first)({ document, sync: async () => {} }) };
  window.Office = {
    onReady: ready => window.addEventListener("load", () => ready({ platform: "Mac" })),
    StartupBehavior: { load: "Load" },
    context: { displayLanguage: "en-US" },
    actions: { associate: (name, action) => { word.actions[name] = action; } },
    addin: { showAsTaskpane: async () => { word.shown++; }, setStartupBehavior: async () => {}, onVisibilityModeChanged: async () => {} }
  };
}

const hit = (key, family, year, title) => ({
  library: "zotero",
  library_name: "Law",
  key,
  uri: `http://zotero.org/groups/7/items/${key}`,
  csl: { id: key, type: "book", title, author: [{ family }], issued: { "date-parts": [[year]] } }
});
const HITS = [hit("AAAAAAAA", "Luhmann", 1993, "Das <Recht> & die Gesellschaft"), hit("BBBBBBBB", "Luhmann", 1972, "Rechtssoziologie")];

/** @param {import("@playwright/test").Page} page @param {string} text Stands before the cursor */
const type = (page, text) => page.evaluate(text => Object.assign(window.word, { text, cursor: text.length }), text);

/** @param {import("@playwright/test").Page} page @param {string} [action] */
const press = (page, action = "Cite") => page.evaluate(action => window.word.actions[action](), action);

/** @param {import("@playwright/test").Page} page @returns {Promise<string>} */
const text = page => page.evaluate(() => window.word.text);

/**
 * Opens the pane with a session.
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<{searches: string[], uses: object[]}>} what the server is asked for from now on
 */
async function openPane(page) {
  const asked = { searches: [], uses: [] };
  await page.route("https://appsforoffice.microsoft.com/**", route => route.fulfill({ contentType: "text/javascript", body: `(${simulateWord})()` }));
  await page.route("**/word_citations/suggestions?**", route => {
    const words = new URL(route.request().url()).searchParams.get("text");
    asked.searches.push(words);
    return route.fulfill({ json: { items: words.startsWith("luhmann") ? HITS : [], unfinished: [] } });
  });
  await page.route("**/word_citations/uses", route => {
    asked.uses.push(route.request().postDataJSON());
    return route.fulfill({ status: 204 });
  });
  await page.goto("/word/index.html");
  await page.locator("#username").fill("ann");
  await page.locator("#password").fill(PASSWORD);
  await page.locator("#log-in").click();
  await expect(page.locator("#user")).toHaveText("Ann");
  // The server has no library in Zotero
  await expect(page.locator("#libraries")).toContainText("no library in Zotero");
  return asked;
}

test("insert a citation with the hotkey", async ({ page }) => {
  const asked = await openPane(page);
  const marked = page.locator("#hits .marked strong");
  await type(page, "Norms (as he says) matter (luhmann recht, 45");
  await press(page);
  await expect(page.locator("#hits button")).toHaveCount(2);
  await expect(marked).toHaveText("Luhmann 1993");
  expect(await text(page)).toBe("Norms (as he says) matter (luhmann recht, 45");
  await press(page, "Next");
  await expect(marked).toHaveText("Luhmann 1972");
  await press(page, "Previous");
  await press(page);
  expect(await text(page)).toBe("Norms (as he says) matter (Luhmann 1993, 45)");
  await expect(page.locator("#hits button")).toHaveCount(0);

  const word = await page.evaluate(() => {
    const { tracking, cursor, xml } = window.word;
    return { tracking, cursor, code: new DOMParser().parseFromString(xml, "text/xml").getElementsByTagName("w:instrText")[0].textContent };
  });
  expect(word.tracking).toBe("TrackAll");
  expect(word.cursor).toBe("Norms (as he says) matter (Luhmann 1993, 45)".length);
  const [, name, json] = /^ ADDIN (ZOTERO_ITEM CSL_CITATION) (\{.*\}) $/.exec(word.code);
  expect(name).toBe("ZOTERO_ITEM CSL_CITATION");
  const uri = HITS[0].uri;
  expect(JSON.parse(json).citationItems).toEqual([{ uris: [uri], itemData: { ...HITS[0].csl, id: uri }, locator: "45", label: "page" }]);
  expect(asked.searches).toEqual(["luhmann recht"]);
  await expect.poll(() => asked.uses).toEqual([{ library: "zotero", key: "AAAAAAAA" }]);
});

test("other words, years, and nothing found", async ({ page }) => {
  const asked = await openPane(page);
  const message = page.locator("#message");
  await type(page, "(luhmann");
  await press(page);
  // The words have changed, so it searches again
  await type(page, "(luhmann, 1972");
  await press(page);
  expect(asked.searches).toEqual(["luhmann", "luhmann, 1972"]);
  expect(await text(page)).toBe("(luhmann, 1972");
  await type(page, "(qqq");
  await press(page);
  await press(page);
  await expect(message).toHaveText("Nothing found for “qqq”.");
  expect(await text(page)).toBe("(qqq");
  await type(page, "");
  await press(page);
  await expect(message).toContainText("Cmd+Option+B");
  // Without a bracket, and two presses at once
  await type(page, "see luhmann");
  await Promise.all([press(page), press(page)]);
  expect(await text(page)).toBe("see (Luhmann 1993)");
});

test("insert from the pane", async ({ page }) => {
  await openPane(page);
  const second = page.locator("#hits button").nth(1);
  await type(page, "x (luhmann");
  await press(page);
  // The pane has taken the focus, and Word reports no cursor any more
  await page.evaluate(() => { window.word.cursor = 0; });
  await second.click();
  await expect.poll(() => text(page)).toBe("x (Luhmann 1972)");

  await type(page, "x (luhmann");
  await press(page);
  await page.evaluate(() => { window.word.text = "xy (luhma"; });
  await second.click();
  await expect(page.locator("#message")).toContainText("The words have changed");
  expect(await text(page)).toBe("xy (luhma");
});

test("settings of Zotero in the document", async ({ page }) => {
  await openPane(page);
  const message = page.locator("#message");
  const settings = prefs => page.evaluate(prefs => {
    const data = `<data data-version="3"><session id="x"/><prefs>${prefs}</prefs></data>`;
    window.word.properties = [{ key: "ZOTERO_PREF_2", value: data.slice(40) }, { key: "ZOTERO_PREF_1", value: data.slice(0, 40) }];
  }, prefs);
  await type(page, "(luhmann");
  await settings('<pref name="fieldType" value="Bookmark"/>');
  await press(page);
  await expect(message).toContainText("bookmarks");
  await settings('<pref name="fieldType" value="Field"/><pref name="noteType" value="1"/>');
  await press(page);
  await expect(message).toContainText("insert a footnote first");
  await expect(page.locator("#hits button")).toHaveCount(0);
  await page.evaluate(() => { window.word.place = "Footnote"; });
  await press(page);
  await press(page);
  expect(await text(page)).toBe("(Luhmann 1993)");
});

test("log out, and a session that has ended", async ({ page, context }) => {
  await openPane(page);
  await page.unroute("**/word_citations/suggestions?**");
  await context.clearCookies();
  await type(page, "(luhmann");
  await press(page);
  await expect(page.locator("#log-in")).toBeVisible();
  await expect(page.locator("#message")).toHaveText("Please log in with your account in Bibliograph.");
  await page.locator("#username").fill("ann");
  await page.locator("#password").fill("wrong");
  await page.locator("#log-in").click();
  await expect(page.locator("#message")).toContainText("That did not work");
});

test("instructions with the file for Word", async ({ page }) => {
  await login(page, "ann");
  const opened = page.waitForEvent("popup");
  await chooseAlternative(page, "application/toolbar/citations", "word_citations");
  const instructions = await opened;
  const downloaded = instructions.waitForEvent("download");
  await instructions.locator(".download:visible").first().click();
  const download = await downloaded;
  expect(download.suggestedFilename()).toBe("bibliograph-127.0.0.1.xml");
  const manifest = await readFile(await download.path(), "utf-8");
  expect(manifest).toMatch(/<Id>[0-9a-f]{8}-[0-9a-f]{4}-8[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}<\/Id>/);
  expect(manifest).toMatch(/<SourceLocation DefaultValue="http:\/\/127\.0\.0\.1:\d+\/word\/index\.html"\/>/);
  expect(manifest).not.toMatch(/[{}]/);
});
