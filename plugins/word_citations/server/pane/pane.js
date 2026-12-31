"use strict";
/*
 * The add-in for Word. The hotkey reads the words before the cursor and shows what Bibliograph finds. Pressed again, it writes
 * the marked item into the document as a field of Zotero, whose own add-in then treats it like its own citations.
 *
 * What was learned with Word for Mac 16.118: every `sync` takes 15 to 150 ms. `insertField` puts the visible text behind the
 * field, so the field is inserted as Office XML. A pane that opens takes the focus, and add-ins cannot give it back. Word then
 * reports no cursor any more, so the place of the words is remembered.
 */

/** @typedef {{ library: string, library_name: string, key: string, uri: string, csl: Object<string, any> }} Hit An item that was found */
/** @typedef {{ raw: string, words: string, locator: string }} Query What was typed */
/** @typedef {{ query: Query, target: Word.Range }} Found What was typed, and where */
/** @typedef {{ query: Query, hits: Hit[], marked: number, target?: Word.Range }} Search The matches that are shown */

const API = "../api/v1/";
const PLUGIN = `${API}plugins/word_citations/`;
const PREFIX = "ADDIN ZOTERO_ITEM CSL_CITATION";
const NOTES = ["Footnote", "Endnote", "NoteItem"];

const TEXTS = {
  en: {
    start: "Type an opening bracket and a few words, for example (luhmann rechtssoz, 45. Then press %1.",
    login: "Please log in with your account in Bibliograph.",
    username: "User name",
    password: "Password",
    logIn: "Log in",
    logOut: "Log out",
    again: "Press the hotkey again to insert the marked match.",
    nothing: "Nothing found for “%1”.",
    unfinished: "Some libraries are still being read: %1. Please try again in a moment.",
    changed: "The words have changed. Please press the hotkey again.",
    inserted: "Inserted: %1",
    footnotes: "This document cites in notes. Please insert a footnote first, and type the words there.",
    bookmarks: "This document keeps its citations as bookmarks. Please choose “Fields” in the document preferences of Zotero.",
    offline: "Bibliograph cannot be reached.",
    failed: "That did not work: %1",
    none: "You have no library in Zotero with a copy in Bibliograph.",
    leftOut: "Not searched, because Bibliograph has no copy: %1",
    noDate: "n.d.",
    and: "and"
  },
  de: {
    start: "Tippen Sie eine öffnende Klammer und ein paar Wörter, zum Beispiel (luhmann rechtssoz, 45. Drücken Sie dann %1.",
    login: "Bitte melden Sie sich mit Ihrem Konto in Bibliograph an.",
    username: "Benutzername",
    password: "Passwort",
    logIn: "Anmelden",
    logOut: "Abmelden",
    again: "Noch einmal drücken fügt den markierten Treffer ein.",
    nothing: "Nichts gefunden für „%1“.",
    unfinished: "Einige Bibliotheken werden noch eingelesen: %1. Bitte versuchen Sie es gleich noch einmal.",
    changed: "Die Wörter haben sich geändert. Bitte drücken Sie die Tasten noch einmal.",
    inserted: "Eingefügt: %1",
    footnotes: "Dieses Dokument zitiert in Fußnoten. Bitte fügen Sie zuerst eine Fußnote ein, und tippen Sie die Wörter dort.",
    bookmarks: "Dieses Dokument speichert Zitate als Textmarken. Bitte wählen Sie in den Dokumenteinstellungen von Zotero „Felder“.",
    offline: "Bibliograph ist nicht erreichbar.",
    failed: "Das hat nicht geklappt: %1",
    none: "Sie haben keine Zotero-Bibliothek, von der Bibliograph eine Kopie hat.",
    leftOut: "Nicht durchsucht, weil Bibliograph keine Kopie hat: %1",
    noDate: "o. J.",
    and: "und"
  }
};

/** @type {Record<string, string>} */
let texts = TEXTS.en;
/** @type {Search | null} */
let open = null;
/** Whether the pane is shown. Showing it again would take the focus away from the text */
let visible = false;
let hotkey = "Ctrl+Alt+B";
/** The actions run one after the other, so that two quick presses do not overlap */
let queue = Promise.resolve();

/** An error with a message for the user */
class Problem extends Error {}

/** @param {string} id @returns {HTMLElement} */
const element = (id) => /** @type {HTMLElement} */ (document.getElementById(id));

/** @param {string} name @param {string} [value] @returns {string} A text in the language of Word */
const tr = (name, value = "") => texts[name].replace("%1", () => value);

/** @param {string} text Shown to the user */
const say = (text) => { element("message").textContent = text; };

// Server

/**
 * Send a request to Bibliograph.
 * @param {string} address @param {string} [method] @param {unknown} [body]
 * @returns {Promise<any>} The answer, or null if it is empty
 */
async function ask(address, method = "GET", body) {
  let response;
  try {
    const options = body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    response = await fetch(address, { method, credentials: "same-origin", ...options });
  } catch {
    throw new Problem(tr("offline"));
  }
  if (response.status === 401 && !address.endsWith("/session")) {
    showLogin();
    throw new Problem(tr("login"));
  }
  const text = await response.text();
  if (!response.ok) {
    let message = "";
    try {
      message = JSON.parse(text).message;
    } catch {
      // Not from the application, but from the web server before it
    }
    throw new Problem(tr("failed", message || String(response.status)));
  }
  return text ? JSON.parse(text) : null;
}

/** Show the form instead of the matches. */
function showLogin() {
  forget();
  element("login").hidden = false;
  element("account").hidden = true;
  element("libraries").textContent = "";
}

/** @param {{ user: { name: string, username: string } | null }} session */
async function showSession({ user }) {
  if (!user) {
    showLogin();
    return say(tr("login"));
  }
  element("login").hidden = true;
  element("account").hidden = false;
  element("user").textContent = user.name || user.username;
  say(tr("start", hotkey));
  const { libraries, left_out: leftOut } = await ask(`${PLUGIN}preparation`, "POST");
  element("libraries").textContent = [
    libraries.length ? "" : tr("none"),
    leftOut.length ? tr("leftOut", leftOut.join(", ")) : ""
  ].filter(Boolean).join(" ");
}

/** Log in with the values of the form. */
async function logIn() {
  const [username, password] = ["username", "password"].map((id) => /** @type {HTMLInputElement} */ (element(id)));
  const credentials = { username: username.value, password: password.value };
  password.value = "";
  await showSession(await ask(`${API}session`, "POST", credentials));
}

/** Log out. */
async function logOut() {
  await ask(`${API}session`, "DELETE");
  showLogin();
  say(tr("login"));
}

// Reading the document

/**
 * Take the typed text apart. A number after the last comma is a page, unless it is a year.
 * @param {string} raw @param {boolean} hasBracket Whether it starts with a bracket
 * @returns {Query}
 */
function parse(raw, hasBracket) {
  const text = hasBracket ? raw.slice(1) : raw;
  const comma = text.lastIndexOf(",");
  const tail = comma < 0 ? "" : text.slice(comma + 1).trim();
  const isYear = tail.length === 4 && Number(tail) >= 1500 && Number(tail) <= 2100;
  const isLocator = /^\d/.test(tail) && !isYear;
  return { raw, words: (isLocator ? text.slice(0, comma) : text).trim(), locator: isLocator ? tail : "" };
}

/** @param {string} text @returns {number} Where the last bracket is that was opened and not closed, or -1 */
function openBracket(text) {
  let closed = 0;
  for (let place = text.length - 1; place >= 0; place--) {
    if (")]".includes(text[place])) {
      closed++;
    } else if ("([".includes(text[place])) {
      if (!closed) {
        return place;
      }
      closed--;
    }
  }
  return -1;
}

/**
 * Read the selected text, or else what stands before the cursor: from the open bracket, or the last word.
 * @param {Word.RequestContext} context
 * @returns {Promise<Found | null>}
 */
async function read(context) {
  const selection = context.document.getSelection();
  const cursor = selection.getRange("Start");
  const before = selection.paragraphs.getFirst().getRange("Start").expandTo(cursor);
  // Searched before anybody knows whether they are there, because each `sync` takes time
  const brackets = new Map(["(", "["].map((sign) => [sign, before.search(sign)]));
  selection.load("text");
  before.load("text");
  brackets.forEach((found) => found.load("items/text"));
  context.document.load("changeTrackingMode");
  await context.sync();
  if (selection.text.trim()) {
    return { query: parse(selection.text.trim(), false), target: selection };
  }
  const text = before.text;
  const bracket = openBracket(text);
  const raw = text.slice(bracket >= 0 ? bracket : text.trimEnd().lastIndexOf(" ") + 1);
  if (!raw.trim()) {
    return null;
  }
  const start = bracket >= 0 ? text[bracket] : raw.trim();
  let found = brackets.get(text[bracket]);
  if (!found) {
    found = before.search(start.replaceAll("^", "^^").slice(0, 200), { matchCase: true });
    found.load("items/text");
    await context.sync();
  }
  // Counted from the end, because hidden codes of fields before it can match too
  const first = found.items[found.items.length - 1 - (raw.split(start).length - 2)];
  return first ? { query: parse(raw, bracket >= 0), target: first.getRange("Start").expandTo(cursor) } : null;
}

/**
 * Why a citation cannot be inserted at the cursor, according to the settings that Zotero keeps in the document.
 * @param {Word.RequestContext} context
 * @returns {Promise<string>} A message, or an empty text
 */
async function obstacle(context) {
  try {
    const { customProperties } = context.document.properties;
    const place = context.document.getSelection().parentBody;
    customProperties.load("items/key,items/value");
    place.load("type");
    await context.sync();
    // Word limits the length of a property, so Zotero uses several
    const parts = new Map(customProperties.items.map(({ key, value }) => [key, String(value)]));
    let data = "";
    for (let number = 1; parts.has(`ZOTERO_PREF_${number}`); number++) {
      data += parts.get(`ZOTERO_PREF_${number}`);
    }
    if (!data) {
      return "";
    }
    const settings = settingsOf(data);
    if (settings.fieldType === "Bookmark") {
      return tr("bookmarks");
    }
    return Number(settings.noteType) > 0 && !NOTES.includes(place.type) ? tr("footnotes") : "";
  } catch (error) {
    console.warn("The settings of Zotero cannot be read", error);
    return "";
  }
}

/** @param {string} data XML or, in some versions of Zotero, JSON @returns {Object<string, unknown>} */
function settingsOf(data) {
  if (data.trimStart().startsWith("{")) {
    return JSON.parse(data).prefs ?? {};
  }
  const xml = new DOMParser().parseFromString(data, "application/xml");
  return Object.fromEntries(Array.from(xml.querySelectorAll("prefs > pref"), (each) => [each.getAttribute("name"), each.getAttribute("value")]));
}

// Writing

/** @param {Hit} hit @returns {{ names: string, year: string, title: string }} For the list, and for the text until Zotero replaces it */
function describe({ csl }) {
  const names = (csl.author ?? csl.editor ?? []).map((/** @type {{ family?: string, given?: string }} */ name) => name.family ?? name.given ?? "");
  const title = String(csl.title ?? "");
  return {
    names: (names.length > 2 ? `${names[0]} et al.` : names.join(` ${tr("and")} `)) || title.slice(0, 30),
    year: String(csl.issued?.["date-parts"]?.[0]?.[0] ?? csl.issued?.literal ?? tr("noDate")),
    title
  };
}

/** @param {Hit} hit @param {string} locator @returns {string} The code of the field, as Zotero writes it */
function codeOf(hit, locator) {
  const letters = Array.from(crypto.getRandomValues(new Uint8Array(8)), (byte) => (byte % 36).toString(36));
  // Without `plainCitation` and `formattedCitation`, Zotero replaces the text without asking
  const citation = {
    citationID: letters.join(""),
    properties: { noteIndex: 0 },
    citationItems: [{ uris: [hit.uri], itemData: { ...hit.csl, id: hit.uri }, ...(locator && { locator, label: "page" }) }],
    schema: "https://github.com/citation-style-language/schema/raw/master/csl-citation.json"
  };
  return ` ${PREFIX} ${JSON.stringify(citation)} `;
}

/** @param {string} text @returns {string} Without characters that XML does not allow */
const escaped = (text) => text.replace(/[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\u{10000}-\u{10ffff}]/gu, "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

/** @param {string} code @param {string} text @returns {string} A document with this field, in the form of Office XML */
function xmlOf(code, text) {
  const mark = (/** @type {string} */ type) => `<w:r><w:fldChar w:fldCharType="${type}"/></w:r>`;
  const body = `<w:p>${mark("begin")}<w:r><w:instrText xml:space="preserve">${escaped(code)}</w:instrText></w:r>${mark("separate")}<w:r><w:t xml:space="preserve">${escaped(text)}</w:t></w:r>${mark("end")}</w:p>`;
  return `<pkg:package xmlns:pkg="http://schemas.microsoft.com/office/2006/xmlPackage"><pkg:part pkg:name="/_rels/.rels" pkg:contentType="application/vnd.openxmlformats-package.relationships+xml"><pkg:xmlData><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships></pkg:xmlData></pkg:part><pkg:part pkg:name="/word/document.xml" pkg:contentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"><pkg:xmlData><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>${body}</w:body></w:document></pkg:xmlData></pkg:part></pkg:package>`;
}

/**
 * Write the citation in place of the typed words, and put the cursor behind it.
 * @param {Word.RequestContext} context @param {Word.Range} target @param {Hit} hit @param {string} locator
 */
async function write(context, target, hit, locator) {
  const { names, year } = describe(hit);
  const text = `(${names} ${year}${locator && `, ${locator}`})`;
  // Zotero cannot read a field whose parts are tracked changes
  const tracking = context.document.changeTrackingMode;
  if (tracking !== "Off") {
    context.document.changeTrackingMode = "Off";
  }
  target.insertOoxml(xmlOf(codeOf(hit, locator), text), "Replace").getRange("After").select("End");
  if (tracking !== "Off") {
    context.document.changeTrackingMode = tracking;
  }
  await context.sync();
  forget();
  say(tr("inserted", text));
  // Only for the order of the suggestions, so nobody waits for it
  ask(`${PLUGIN}uses`, "POST", { library: hit.library, key: hit.key }).catch((error) => console.warn(error));
}

/**
 * Insert a match at the place where the words were when the hotkey was pressed.
 * @param {Hit} hit
 */
async function insertFromPane(hit) {
  const { target, query } = open ?? {};
  if (!target || !query) {
    return;
  }
  await Word.run(target, async (context) => {
    target.load("text");
    context.document.load("changeTrackingMode");
    await context.sync();
    // A selection can have spaces around the words
    if (target.text.trim() !== query.raw.trim()) {
      return say(tr("changed"));
    }
    await write(context, target, hit, query.locator);
  });
}

// Matches

/** Forget the matches. */
function forget() {
  open?.target?.untrack();
  open = null;
  show();
}

/** Show the matches. */
function show() {
  element("hits").replaceChildren(...(open?.hits ?? []).map((hit, index) => {
    const { names, year, title } = describe(hit);
    const [item, button] = ["li", "button"].map((tag) => document.createElement(tag));
    for (const [tag, text] of [["strong", `${names} ${year}`], ["span", title], ["small", hit.library_name]]) {
      const line = document.createElement(tag);
      line.textContent = text;
      button.append(line);
    }
    button.classList.toggle("marked", index === open?.marked);
    button.addEventListener("click", () => act(() => insertFromPane(hit)));
    item.append(button);
    return item;
  }));
}

/** The hotkey: show matches, or insert the marked one if the words are still the same. */
async function cite() {
  await Word.run(async (context) => {
    const found = await read(context);
    const marked = open?.hits[open.marked];
    if (marked && found?.query.raw === open?.query.raw) {
      return write(context, found.target, marked, open.query.locator);
    }
    if (!found) {
      if (marked) {
        return insertFromPane(marked);
      }
      showPane();
      return say(tr("start", hotkey));
    }
    forget();
    const { query, target } = found;
    if (!query.words) {
      showPane();
      return say(tr("start", hotkey));
    }
    target.track();
    const [problem, answer] = await Promise.all([
      obstacle(context),
      ask(`${PLUGIN}suggestions?${new URLSearchParams({ text: query.words.slice(0, 300) })}`)
    ]).catch((error) => {
      target.untrack();
      showPane();
      throw error;
    });
    if (problem) {
      target.untrack();
      showPane();
      return say(problem);
    }
    open = { query, hits: answer.items, marked: 0, target };
    show();
    const unfinished = answer.unfinished.length ? tr("unfinished", answer.unfinished.join(", ")) : "";
    say([answer.items.length ? tr("again") : tr("nothing", query.words), unfinished].filter(Boolean).join(" "));
    showPane();
  });
}

/** Show the pane if it is hidden. */
function showPane() {
  if (!visible) {
    visible = true;
    Office.addin.showAsTaskpane().catch((/** @type {unknown} */ error) => console.warn(error));
  }
}

/** @param {number} step Mark another match */
async function mark(step) {
  if (open?.hits.length) {
    open.marked = (open.marked + step + open.hits.length) % open.hits.length;
    show();
    document.querySelector("#hits .marked")?.scrollIntoView({ block: "nearest" });
  }
}

// Start

/** @param {() => Promise<void>} action @returns {Promise<void>} When it has finished */
function act(action) {
  queue = queue.then(async () => {
    try {
      await action();
    } catch (error) {
      console.warn(error);
      const { code, message } = /** @type {{ code?: string, message?: string }} */ (error);
      say(error instanceof Problem ? error.message : tr("failed", [code, message].filter(Boolean).join(", ")));
    }
  });
  return queue;
}

Office.onReady(async ({ platform }) => {
  texts = (Office.context.displayLanguage ?? navigator.language).startsWith("de") ? TEXTS.de : TEXTS.en;
  hotkey = platform === "Mac" ? "Cmd+Option+B" : "Ctrl+Alt+B";
  document.documentElement.lang = texts === TEXTS.de ? "de" : "en";
  for (const [id, name] of [["username-label", "username"], ["password-label", "password"], ["log-in", "logIn"], ["log-out", "logOut"]]) {
    element(id).textContent = tr(name);
  }
  Office.actions.associate("Cite", () => act(cite));
  Office.actions.associate("Next", () => act(() => mark(1)));
  Office.actions.associate("Previous", () => act(() => mark(-1)));
  element("login").addEventListener("submit", (event) => {
    event.preventDefault();
    act(logIn);
  });
  element("log-out").addEventListener("click", () => act(logOut));
  // If the pane has the focus, the usual keys work there too
  document.addEventListener("keydown", (event) => {
    if (event.metaKey || event.ctrlKey || event.altKey || /** @type {HTMLElement} */ (event.target).closest("button, input")) {
      return;
    }
    const marked = open?.hits[open.marked];
    if (event.key === "Enter" && marked) {
      act(() => insertFromPane(marked));
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      act(() => mark(event.key === "ArrowDown" ? 1 : -1));
    }
  });
  act(async () => showSession(await ask(`${API}session`)));
  try {
    await Office.addin.onVisibilityModeChanged(({ visibilityMode }) => { visible = visibilityMode === "Taskpane"; });
    // From now on, Word starts the add-in with this document, so that the hotkey works at once
    await Office.addin.setStartupBehavior(Office.StartupBehavior.load);
  } catch (error) {
    console.warn("The hotkey works only after the pane was opened", error);
  }
});
