"use strict";
/*
 * Trial for a Word add-in that inserts citations as fields of Zotero. The data are fixed. Nothing is sent anywhere.
 */

/** @typedef {{ uris: string[], csl: Object<string, unknown> }} Entry An item, with its data in the form of CSL */
/** @typedef {{ raw: string, words: string, locator: string, bracket: boolean }} Query What was typed */

/** @param {string} type @param {string} family @param {string} given @param {number} year @param {string} title @returns {Entry} */
const sample = (type, family, given, year, title) => ({
  uris: [`http://zotero.org/groups/0/items/${family.slice(0, 4).toUpperCase()}${year}`],
  csl: { type, title, author: [{ family, given }], issued: { "date-parts": [[year]] } },
});
/** @type {Entry[]} These are not in Zotero, so Zotero has to use the data in the field */
const SAMPLES = [
  sample("book", "Luhmann", "Niklas", 1972, "Rechtssoziologie"),
  sample("book", "Luhmann", "Niklas", 1993, "Das Recht der Gesellschaft"),
  sample("book", "Ehrlich", "Eugen", 1913, "Grundlegung der Soziologie des Rechts"),
  sample("book", "Weber", "Max", 1922, "Wirtschaft und Gesellschaft"),
  sample("book", "Teubner", "Gunther", 1989, "Recht als autopoietisches System"),
];
const PREFIX = "ADDIN ZOTERO_ITEM CSL_CITATION";
const MAX_HITS = 8;

/** @type {Entry[]} */
let entries = [...SAMPLES];
/** @type {{ raw: string, words: string, locator: string, bracket: boolean, hits: Entry[], marked: number } | null} */
let open = null;
/** Whether the pane is shown. Showing it again would take the focus away from the text */
let visible = false;
/** The actions run one after the other, so that two quick presses do not overlap */
let queue = Promise.resolve();

/** @param {string} id @returns {HTMLElement} */
const element = (id) => /** @type {HTMLElement} */ (document.getElementById(id));

/** @param {string} text Shown to the user */
const say = (text) => { element("message").textContent = text; };

/** @param {string} text Added to the report */
const note = (text) => { element("report").textContent += `${new Date().toISOString().slice(11, 23)} ${text}\n`; };

/** @param {string} text @returns {string} Without case and accents */
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** @param {Entry} entry @returns {{ names: string, year: string, title: string }} */
function describe(entry) {
  const { author, editor, issued, title } = /** @type {any} */ (entry.csl);
  const names = (author ?? editor ?? []).map((/** @type {any} */ name) => name.family ?? name.literal ?? "");
  const shown = names.length > 2 ? `${names[0]} et al.` : names.join(" and ");
  return { names: shown || String(title ?? "").slice(0, 30), year: String(issued?.["date-parts"]?.[0]?.[0] ?? "n.d."), title: String(title ?? "") };
}

/**
 * Take the typed text apart.
 * @param {string} raw @param {boolean} bracket Whether it starts with a bracket
 * @returns {Query}
 */
function parse(raw, bracket) {
  const text = bracket ? raw.slice(1) : raw;
  const comma = text.lastIndexOf(",");
  const tail = comma < 0 ? "" : text.slice(comma + 1).trim();
  const number = Number(tail);
  const isYear = tail.length === 4 && number >= 1500 && number <= 2100;
  const isLocator = /^\d/.test(tail) && !isYear;
  return { raw, bracket, words: (isLocator ? text.slice(0, comma) : text).replaceAll(",", " ").trim(), locator: isLocator ? tail : "" };
}

/** @param {string} words @returns {Entry[]} The best first */
function search(words) {
  const wanted = plain(words).split(/\s+/).filter(Boolean);
  if (!wanted.length) return [];
  const rated = entries.map((entry) => {
    const { names, year, title } = describe(entry);
    let rating = 0;
    for (const word of wanted) {
      const points = plain(names).includes(word) ? 5 : year.includes(word) ? 3 : plain(title).includes(word) ? 1 : 0;
      if (!points) return { entry, rating: 0 };
      rating += points;
    }
    return { entry, rating };
  });
  return rated.filter((each) => each.rating).sort((a, b) => b.rating - a.rating).slice(0, MAX_HITS).map((each) => each.entry);
}

/**
 * Where the last bracket is that was opened and not closed.
 * @param {string} text @returns {number} -1 if there is none
 */
function openBracket(text) {
  let closed = 0;
  for (let place = text.length - 1; place >= 0; place--) {
    if (text[place] === ")" || text[place] === "]") closed++;
    else if (text[place] === "(" || text[place] === "[") {
      if (!closed) return place;
      closed--;
    }
  }
  return -1;
}

/**
 * Read what stands before the cursor.
 * @param {Word.RequestContext} context
 * @returns {Promise<{ query: Query, target: Word.Range } | null>}
 */
async function read(context) {
  const selection = context.document.getSelection();
  const cursor = selection.getRange("Start");
  const before = selection.paragraphs.getFirst().getRange("Start").expandTo(cursor);
  selection.load("text");
  before.load("text");
  await context.sync();
  if (selection.text.trim()) return { query: parse(selection.text.trim(), false), target: selection };
  const text = before.text;
  const bracket = openBracket(text);
  const place = bracket >= 0 ? bracket : text.trimEnd().lastIndexOf(" ") + 1;
  const raw = text.slice(place);
  if (!raw.trim()) {
    note(`Nothing before the cursor: selected "${selection.text}", ${text.length} characters before it in the paragraph`);
    return null;
  }
  // The start is looked up as text. Counting from the end, because hidden codes of fields before it can match too
  const start = bracket >= 0 ? text[bracket] : raw.trim();
  const after = text.slice(place).split(start).length - 2;
  const found = before.search(start.replaceAll("^", "^^").slice(0, 200), { matchCase: true });
  found.load("items");
  await context.sync();
  const first = found.items[found.items.length - 1 - after];
  if (!first) {
    note(`The start of "${raw}" was not found`);
    return null;
  }
  return { query: parse(raw, bracket >= 0), target: first.getRange("Start").expandTo(cursor) };
}

/** @param {Entry} entry @param {string} locator @returns {string} The code of the field */
function codeOf(entry, locator) {
  const id = Array.from(crypto.getRandomValues(new Uint8Array(8)), (byte) => (byte % 36).toString(36)).join("");
  const citation = {
    citationID: id,
    properties: { noteIndex: 0 },
    citationItems: [{ uris: entry.uris, itemData: { ...entry.csl, id: entry.uris[0] }, ...(locator && { locator, label: "page" }) }],
    schema: "https://github.com/citation-style-language/schema/raw/master/csl-citation.json",
  };
  return ` ${PREFIX} ${JSON.stringify(citation)} `;
}

/** @param {string} text @returns {string} */
const escaped = (text) => text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

/** @param {string} code @param {string} text @returns {string} A document with this field, in the form of Office XML */
function xmlOf(code, text) {
  const char = (/** @type {string} */ type) => `<w:r><w:fldChar w:fldCharType="${type}"/></w:r>`;
  const body = `<w:p>${char("begin")}<w:r><w:instrText xml:space="preserve">${escaped(code)}</w:instrText></w:r>${char("separate")}<w:r><w:t xml:space="preserve">${escaped(text)}</w:t></w:r>${char("end")}</w:p>`;
  return `<pkg:package xmlns:pkg="http://schemas.microsoft.com/office/2006/xmlPackage"><pkg:part pkg:name="/_rels/.rels" pkg:contentType="application/vnd.openxmlformats-package.relationships+xml"><pkg:xmlData><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships></pkg:xmlData></pkg:part><pkg:part pkg:name="/word/document.xml" pkg:contentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"><pkg:xmlData><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>${body}</w:body></w:document></pkg:xmlData></pkg:part></pkg:package>`;
}

/**
 * The ways to write a field. Each replaces the range and puts the cursor behind the field.
 * @type {Object<string, { label: string, write: (context: Word.RequestContext, target: Word.Range, code: string, text: string) => Promise<void> }>}
 */
const WAYS = {
  xml: {
    label: "Office XML",
    write: async (context, target, code, text) => {
      target.insertOoxml(xmlOf(code, text), "Replace").getRange("After").select("End");
      await context.sync();
    },
  },
  xmlEnd: {
    label: "Office XML at the end of an empty range",
    write: async (context, target, code, text) => {
      target.insertText("", "Replace").insertOoxml(xmlOf(code, text), "End").getRange("After").select("End");
      await context.sync();
    },
  },
  steps: {
    label: "field, step by step",
    write: async (context, target, code, text) => {
      const field = target.insertField("Replace", "Addin", "", false);
      await context.sync();
      field.code = code;
      await context.sync();
      field.showCodes = false;
      await context.sync();
      field.result.insertText(text, "Replace");
      await context.sync();
      field.result.getRange("After").select("End");
      await context.sync();
    },
  },
  selected: {
    label: "field with the text first",
    write: async (context, target, code, text) => {
      const field = target.insertField("Replace", "Addin", "", false);
      field.result.insertText(text, "Replace");
      await context.sync();
      field.code = code;
      field.showCodes = false;
      field.result.getRange("After").select("End");
      await context.sync();
    },
  },
  parameter: {
    label: "field with the code as parameter",
    write: async (context, target, code, text) => {
      const field = target.insertField("Replace", "Addin", code.trim().slice("ADDIN ".length), false);
      field.showCodes = false;
      field.result.insertText(text, "Replace");
      field.result.getRange("After").select("End");
      await context.sync();
    },
  },
};

/**
 * Write the citation in place of the typed words.
 * @param {Entry} entry @param {string} locator
 */
async function insert(entry, locator) {
  const started = performance.now();
  const { names, year } = describe(entry);
  const text = `(${names} ${year}${locator && `, ${locator}`})`;
  const way = /** @type {HTMLSelectElement} */ (element("way")).value;
  const done = await Word.run(async (context) => {
    const found = await read(context);
    if (!found) return false;
    const readAt = performance.now();
    context.document.load("changeTrackingMode");
    await context.sync();
    const tracking = context.document.changeTrackingMode;
    if (tracking !== "Off") context.document.changeTrackingMode = "Off";
    try {
      await WAYS[way].write(context, found.target, codeOf(entry, locator), text);
    } finally {
      if (tracking !== "Off") {
        context.document.changeTrackingMode = tracking;
        await context.sync();
      }
    }
    note(`Read again in ${Math.round(readAt - started)} ms, written as ${way} in ${Math.round(performance.now() - readAt)} ms`);
    return true;
  });
  if (!done) return say("Nothing was inserted: the typed words are not before the cursor.");
  say(`Inserted: ${text}`);
  open = null;
  show();
}

const TRY = "Way ";
const TYPED = "(typed words, 45";

/** Write a citation in each way into a paragraph of its own, and a stroke at the cursor. */
async function tryAll() {
  for (const [way, { label, write }] of Object.entries(WAYS)) {
    try {
      await Word.run(async (context) => {
        const paragraph = context.document.body.insertParagraph(`${TRY}${way}: before ${TYPED} after.`, "End");
        const found = paragraph.search(TYPED, { matchCase: true });
        found.load("items");
        await context.sync();
        const started = performance.now();
        await write(context, found.items[0], codeOf(SAMPLES[0], "45"), "(Luhmann 1972, 45)");
        note(`${way} (${label}): ${Math.round(performance.now() - started)} ms`);
        context.document.getSelection().insertText("|", "End");
        await context.sync();
      });
    } catch (error) {
      note(`${way} failed: ${messageOf(error)}`);
    }
  }
  await look();
  say('Now press "Refresh" in Zotero, then "Look again", then copy the report.');
}

/**
 * The structure of a paragraph in short form, for example `P[ "before " {code 475 | "(Luhmann 1972)" } " after" ]`.
 * @param {string} xml @returns {string}
 */
function outline(xml) {
  const body = new DOMParser().parseFromString(xml, "text/xml").getElementsByTagName("w:body")[0];
  if (!body) return "no content";
  /** @param {Element} node @returns {string} */
  const of = (node) => {
    switch (node.nodeName) {
      case "w:t": return `"${node.textContent}" `;
      case "w:instrText": return `code ${node.textContent?.length}${node.textContent?.includes("ZOTERO_ITEM") ? " Zotero" : ""} `;
      case "w:fldChar": return { begin: "{ ", separate: "| ", end: "} " }[node.getAttribute("w:fldCharType") ?? ""] ?? "? ";
      case "w:sectPr": return "";
      case "w:p": return `P[ ${Array.from(node.children, of).join("")}] `;
      default: return Array.from(node.children, of).join("");
    }
  };
  return of(body).trim();
}

/** Report how the citations of `tryAll` look in the document. */
async function look() {
  await Word.run(async (context) => {
    const { paragraphs } = context.document.body;
    paragraphs.load("items/text");
    await context.sync();
    const first = paragraphs.items.findIndex(({ text }) => text.startsWith(TRY));
    const found = first < 0 ? [] : paragraphs.items.slice(first).map((paragraph) => paragraph.getOoxml());
    await context.sync();
    note(`${paragraphs.items.length} paragraphs, from "${TRY}" on:\n${found.map(({ value }) => outline(value)).join("\n")}`);
  });
}

/** @param {unknown} error @returns {string} */
function messageOf(error) {
  const { code, message, debugInfo } = /** @type {any} */ (error);
  return [code, message, debugInfo?.errorLocation].filter(Boolean).join(", ");
}

/** Show the matches. */
function show() {
  element("hits").replaceChildren(...(open?.hits ?? []).map((entry, index) => {
    const { names, year, title } = describe(entry);
    const [item, button, head, line] = ["li", "button", "strong", "span"].map((tag) => document.createElement(tag));
    head.textContent = `${names} ${year}`;
    line.textContent = title;
    button.classList.toggle("marked", index === open?.marked);
    button.addEventListener("click", () => act("Click", () => insert(entry, open?.locator ?? "")));
    button.append(head, line);
    item.append(button);
    return item;
  }));
}

/** The hotkey: show matches, or insert the marked one if the words are still the same. */
async function cite() {
  const started = performance.now();
  if (!visible) await Office.addin.showAsTaskpane();
  const shown = performance.now();
  const query = await Word.run(async (context) => (await read(context))?.query);
  note(`Pane was ${visible ? "" : "not "}visible, ${Math.round(shown - started)} ms to show it, ${Math.round(performance.now() - shown)} ms to read "${query?.raw ?? ""}", the pane has the focus: ${document.hasFocus()}`);
  visible = true;
  if (!query) return say("Type a bracket and a few words, then press the hotkey.");
  if (open?.hits.length && open.raw === query.raw) return insert(open.hits[open.marked], open.locator);
  const hits = search(query.words);
  open = { ...query, hits, marked: 0 };
  show();
  say(hits.length ? "Press the hotkey again to insert the marked match." : `Nothing found for "${query.words}".`);
}

/** @param {number} step Mark another match */
async function mark(step) {
  if (!open?.hits.length) return;
  open.marked = (open.marked + step + open.hits.length) % open.hits.length;
  show();
}

/** Add the items that Zotero has cited in this document, so that the trial can use real ones. */
async function readCitations() {
  await Word.run(async (context) => {
    const fields = context.document.body.fields;
    fields.load("items/code");
    await context.sync();
    const known = new Set(entries.flatMap((entry) => entry.uris));
    let added = 0;
    for (const { code } of fields.items) {
      if (!code.includes(PREFIX)) continue;
      const { citationItems } = JSON.parse(code.slice(code.indexOf("{"), code.lastIndexOf("}") + 1));
      for (const { uris, itemData } of citationItems) {
        if (!uris?.length || !itemData || uris.some((/** @type {string} */ uri) => known.has(uri))) continue;
        uris.forEach((/** @type {string} */ uri) => known.add(uri));
        entries.push({ uris, csl: itemData });
        added++;
      }
    }
    note(`${fields.items.length} fields in the document, ${added} new items`);
    say(`${added} items added from this document.`);
  });
}

/** @param {string} name @param {() => Promise<void>} action @returns {Promise<void>} */
function act(name, action) {
  queue = queue.then(async () => {
    note(name);
    try {
      await action();
    } catch (error) {
      note(`Error: ${messageOf(error)}`);
      say("That did not work. The report below says why.");
    }
  });
  return queue;
}

Office.onReady(async ({ host, platform }) => {
  Office.actions.associate("Cite", () => act("Hotkey", cite));
  Office.actions.associate("Next", () => act("Next", () => mark(1)));
  Office.actions.associate("Previous", () => act("Previous", () => mark(-1)));
  element("way").replaceChildren(...Object.entries(WAYS).map(([value, { label }]) => new Option(label, value)));
  element("try").addEventListener("click", () => act("Try all ways", tryAll));
  element("look").addEventListener("click", () => act("Look again", look));
  // If the pane has the focus, the usual keys work there too
  document.addEventListener("keydown", (event) => {
    if (event.metaKey || event.ctrlKey || event.altKey || /** @type {HTMLElement} */ (event.target).closest("button, select, summary")) return;
    if (event.key === "Enter" && open?.hits.length) act("Enter", () => insert(open.hits[open.marked], open.locator));
    if (event.key === "ArrowDown") act("Down", () => mark(1));
    if (event.key === "ArrowUp") act("Up", () => mark(-1));
  });
  element("read").addEventListener("click", () => act("Read citations", readCitations));
  element("copy").addEventListener("click", () => {
    const range = document.createRange();
    range.selectNodeContents(element("report"));
    getSelection()?.removeAllRanges();
    getSelection()?.addRange(range);
    document.execCommand("copy");
  });
  const has = (/** @type {string} */ set, /** @type {string} */ version) => `${set} ${version}: ${Office.context.requirements.isSetSupported(set, version)}`;
  note([host, platform, Office.context.diagnostics?.version, has("WordApi", "1.5"), has("SharedRuntime", "1.1"), has("KeyboardShortcuts", "1.1")].join(", "));
  say("Type for example (luhmann recht, 45 and press Cmd+Option+B or Ctrl+Alt+B.");
  try {
    await Office.addin.onVisibilityModeChanged(({ visibilityMode }) => {
      visible = visibilityMode === "Taskpane";
      note(`Pane: ${visibilityMode}`);
    });
  } catch (error) {
    note(`Visibility: ${messageOf(error)}`);
  }
  try {
    // From now on, Word starts the add-in with this document, so that the hotkey works at once
    await Office.addin.setStartupBehavior(Office.StartupBehavior.load);
  } catch (error) {
    note(`Start with the document: ${messageOf(error)}`);
  }
});
