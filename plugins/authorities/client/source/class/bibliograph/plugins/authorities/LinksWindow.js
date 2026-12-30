/**
 * A window in which users edit the links of a name with entries of authority files, and the printed name.
 *
 * It never links an entry by itself, because different persons have the same name. Nothing is stored before the user clicks
 * "Save": new entries and other names for entries are stored then too.
 *
 * Object IDs below `application/workspace/references/authorities`: `printed-0` and `printed-1` (the fields of the printed
 * name), `linked-<number>` with `up`, `rename` and `remove`, `suggestion-<number>` with `add`, `source`, `text`, `search`,
 * `message`, `found-<number>` with `add`, `create`, `items`, `cancel` and `save`. The parts of the entries are described in
 * {@link bibliograph.plugins.authorities.EntryRow}.
 *
 * @typedef {{pid: string, name: string, note: string}} Entry
 * @typedef {{pid: string, state: "known"|"missing"|"failed"|"no_file", name: string, note: string,
 *   suggestions: Array<{pid: string, label: string}>}} Description
 * @typedef {{printed: string[], pids: string[], name: string}} Links
 */
@qx.define.Class()
class LinksWindow extends bibliograph.Window {
  /** How high the list of links gets before it scrolls */
  static #HEIGHT = 240;

  #options;

  /** @type {PromiseWithResolvers<Links|null>} */
  #answer = Promise.withResolvers();

  /**
   * The links as the user has arranged them. New entries of the library have no identifier yet. `rename` is the name that
   * the library shall show, empty for the one of the authority file, or null if it stays
   *
   * @type {Array<{pid: string|null, name: string, note: string, state: string, rename: string|null,
   *   suggestions: Array<{pid: string, label: string}>}>}
   */
  #links;

  /** @type {Array<{entry: Entry, button: qx.ui.form.Button}>} what the search has found */
  #found = [];

  /** @type {qx.ui.form.TextField[]} */
  #printed;

  #linkedPart = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
  #linkedList = new qx.ui.container.Composite(new qx.ui.layout.VBox());
  #linkedScroll = new qx.ui.container.Scroll(this.#linkedList).set({ decorator: "main" });
  #foundList = new qx.ui.container.Composite(new qx.ui.layout.VBox());

  /** Counts the searches, because an older one can end later */
  #searches = 0;

  /**
   * @param {object} options
   * @param {string[]} options.printed the parts of the printed name: family and given name, or the whole name
   * @param {string[]} options.pids present identifiers
   * @param {boolean} options.editable otherwise, the user can only look at the links
   * @param {boolean} options.isSingle whether another link replaces the present one
   * @param {Array<{id: string, label: string}>} options.sources authority files that can be searched
   * @param {(pid: string|null) => string} options.fileOf the name of the authority file to which an identifier belongs
   * @param {bibliograph.Context["dialogs"]} options.dialogs
   * @param {(source: string, text: string) => Promise<Entry[]>} options.find
   * @param {(pid: string) => Promise<Description>} options.describe
   * @param {(name: string) => Promise<Entry>} options.create adds an entry to the library
   * @param {(pid: string, name: string) => Promise<void>} options.rename changes the name in this library
   * @param {(pids: string[]) => Promise<void>} options.showItems shows all items with one of the identifiers
   */
  constructor(options) {
    const text = options.printed.filter(Boolean).join(", ");
    super(qx.locale.Manager.tr("Whom or what does “%1” stand for?", text || "…"));
    this.#options = options;
    this.#links = options.pids.map(pid => LinksWindow.#link({ pid }));
    this.set({
      layout: new qx.ui.layout.VBox(10),
      modal: true,
      showMinimize: false,
      width: 680,
      height: options.editable ? 600 : 360,
      contentPadding: 12
    });
    this.#addPrinted();
    this.#linkedPart.add(LinksWindow.#heading(this.tr("Linked entries")));
    this.#linkedPart.add(this.#linkedScroll, { flex: 1 });
    this.add(this.#linkedPart, { flex: options.editable ? 0 : 1 });
    if (options.editable) {
      this.#addSearch(text);
    }
    this.#addButtons();
    this.#showLinks();

    this.addListener("appear", () => this.center());
    this.addListener("close", () => this.#answer.resolve(null));
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Escape") {
        this.close();
      }
    });
  }

  /**
   * Opens the window. If there are no links yet, it searches for the name.
   *
   * @returns {Promise<Links|null>} null if the user closes the window without saving
   */
  ask() {
    this.open();
    this.#links.forEach(link => this.#describe(link));
    if (this.#options.editable) {
      this.getQxObject("text").focus();
      if (!this.#links.length) {
        this.#search();
      }
    } else {
      this.getQxObject("cancel").focus();
    }
    return this.#answer.promise;
  }

  // Parts

  /** Adds the fields for the printed name */
  #addPrinted() {
    const { printed, editable } = this.#options;
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    row.add(new qx.ui.basic.Label(this.tr("Printed name")).set({ alignY: "middle", width: 110 }));
    const placeholders = printed.length > 1 ? [this.tr("Family name"), this.tr("Given name")] : [this.tr("Name")];
    this.#printed = printed.map((value, index) => {
      const field = new qx.ui.form.TextField(value).set({ placeholder: placeholders[index], readOnly: !editable });
      field.setToolTipText(this.tr("As in the publication, for citations and exports"));
      this.addOwnedQxObject(field, `printed-${index}`);
      row.add(field, { flex: 1 });
      return field;
    });
    this.add(row);
  }

  /**
   * Adds the part to find entries
   *
   * @param {string} text what to search for
   */
  #addSearch(text) {
    this.add(LinksWindow.#heading(this.tr("Find an entry")));
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    this.#options.sources.forEach(({ id, label }) => this.getQxObject("source").add(new qx.ui.form.ListItem(label, null, id)));
    this.getQxObject("text").setValue(text);
    row.add(this.getQxObject("source"));
    row.add(this.getQxObject("text"), { flex: 1 });
    row.add(this.getQxObject("search"));
    this.add(row);
    this.add(this.getQxObject("message"));
    this.add(new qx.ui.container.Scroll(this.#foundList).set({ decorator: "main", minHeight: 60 }), { flex: 1 });
  }

  /** Adds the buttons below */
  #addButtons() {
    const { editable, pids } = this.#options;
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    if (editable) {
      buttons.add(this.getQxObject("create"));
    }
    buttons.add(this.getQxObject("items").set({ enabled: pids.length > 0 }));
    buttons.add(new qx.ui.core.Spacer(), { flex: 1 });
    buttons.add(this.getQxObject("cancel"));
    if (editable) {
      buttons.add(this.getQxObject("save"));
    }
    this.add(buttons);
  }

  /** @returns {qx.ui.form.SelectBox} the authority file */
  @qx.define.Object()
  source() {
    const box = new qx.ui.form.SelectBox().set({ width: 130 });
    box.addListener("changeSelection", () => {
      if ((this.isVisible() || this.isDetached()) && this.getQxObject("text").getValue()?.trim()) {
        this.#search();
      }
    });
    return box;
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.define.Object()
  text() {
    const field = new qx.ui.form.TextField().set({ placeholder: this.tr("Name or identifier") });
    field.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Enter") {
        this.#search();
      }
    });
    return field;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object("search")
  searchButton() {
    return this.#button(this.tr("Search"), () => this.#search());
  }

  /** @returns {qx.ui.basic.Label} what the search has found, or why something has failed */
  @qx.define.Object()
  message() {
    return new qx.ui.basic.Label("").set({ rich: true, visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} adds an entry for a name that no authority file has */
  @qx.define.Object("create")
  createButton() {
    const button = this.#button(this.tr("New entry in this library"), async () => {
      const name = await this.#options.dialogs.prompt(this.tr("Name of the new entry in this library"), {
        value: this.getQxObject("text").getValue() ?? ""
      });
      if (name?.trim()) {
        this.#append(LinksWindow.#link({ pid: null, name: name.trim(), state: "known" }));
        this.#showLinks();
      }
    });
    button.setToolTipText(this.tr("For a name that no authority file has"));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object("items")
  itemsButton() {
    const button = this.#button(this.tr("Show all items"), async () => {
      this.close();
      await this.#options.showItems(this.#options.pids);
    });
    button.setToolTipText(this.tr("Closes this window without saving, and shows the items with these links"));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object("cancel")
  cancelButton() {
    return this.#button(this.#options.editable ? this.tr("Cancel") : this.tr("Close"), () => this.close());
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object("save")
  saveButton() {
    const button = this.#button(this.tr("Save"), async () => {
      button.setEnabled(false);
      try {
        await this.#save();
      } finally {
        if (!this.isDisposed()) {
          button.setEnabled(true);
        }
      }
    });
    return button.set({ appearance: "primary-button" });
  }

  /**
   * @param {string} label
   * @param {() => unknown} execute may be asynchronous
   * @returns {qx.ui.form.Button} it shows errors in the window
   */
  #button(label, execute) {
    const button = new qx.ui.form.Button(label);
    button.addListener("execute", () => this.#attempt(execute));
    return button;
  }

  /**
   * @param {() => unknown} work may be asynchronous
   * @returns {Promise<void>}
   */
  async #attempt(work) {
    try {
      await work();
    } catch (error) {
      this.#report(error.message, true);
    }
  }

  /**
   * @param {string} text
   * @returns {qx.ui.basic.Label}
   */
  static #heading(text) {
    return new qx.ui.basic.Label(text).set({ font: "bold" });
  }

  // Links

  /**
   * @param {{pid: string|null, name?: string, note?: string, state?: string}} entry
   * @returns {{pid: string|null, name: string, note: string, state: string, rename: null, suggestions: []}}
   */
  static #link({ pid, name = "", note = "", state = "loading" }) {
    return { pid, name, note, state, rename: null, suggestions: [] };
  }

  /**
   * @param {{pid: string|null}} link
   */
  #append(link) {
    this.#links = [...(this.#options.isSingle ? [] : this.#links), link];
  }

  /**
   * @param {{pid: string, name?: string, note?: string}} entry
   */
  #add(entry) {
    if (!this.#links.some(({ pid }) => pid === entry.pid)) {
      const link = LinksWindow.#link(entry);
      this.#append(link);
      this.#showLinks();
      this.#describe(link);
    }
  }

  /**
   * Loads what is known about a linked entry
   *
   * @param {{pid: string, name: string, note: string, state: string, suggestions: object[]}} link
   * @returns {Promise<void>}
   */
  async #describe(link) {
    try {
      const { state, name, note, suggestions } = await this.#options.describe(link.pid);
      Object.assign(link, { state, name: name || link.name, note: note || link.note, suggestions });
    } catch {
      link.state = "failed";
    }
    if (!this.isDisposed()) {
      this.#showLinks();
    }
  }

  /**
   * @param {{name: string, rename: string|null}} link
   * @returns {string} the name that the library shows, empty if it is not known
   */
  static #nameOf({ name, rename }) {
    return rename || name;
  }

  /** Shows the links and the suggestions again */
  #showLinks() {
    const position = this.#linkedScroll.getScrollY();
    LinksWindow.#empty(this, this.#linkedList);
    const { editable, fileOf } = this.#options;
    const shown = this.#links.find(link => LinksWindow.#nameOf(link));
    this.#links.forEach((link, index) => {
      const row = new bibliograph.plugins.authorities.EntryRow({ pid: link.pid, file: fileOf(link.pid) });
      const name = link.rename === "" ? this.tr("Name of the authority file") : LinksWindow.#nameOf(link) || link.pid;
      row.describe({ name, ...this.#noteOf(link), isShown: link === shown });
      if (editable) {
        const up = { icon: "@BootstrapIcons/arrow-up/14", toolTip: this.tr("Move up. The library shows the name of the first entry") };
        row.addButton("up", up, () => this.#moveUp(link)).setEnabled(index > 0);
        const rename = { icon: "@BootstrapIcons/pencil/14", toolTip: this.tr("Show another name in this library") };
        row.addButton("rename", rename, () => this.#attempt(() => this.#rename(link)));
        const remove = { icon: "@BootstrapIcons/x-lg/14", toolTip: this.tr("Remove the link") };
        row.addButton("remove", remove, () => this.#remove(link));
      }
      this.addOwnedQxObject(row, `linked-${index}`);
      this.#linkedList.add(row);
    });
    if (editable) {
      this.#suggestions().forEach(({ pid, label, from }, index) => {
        const row = new bibliograph.plugins.authorities.EntryRow({ pid, file: label });
        row.describe({ name: this.tr("Also in %1, according to %2", label, from), note: "" });
        row.getQxObject("name").resetFont();
        row.addButton("add", { label: this.tr("Add this link") }, () => this.#add({ pid }));
        this.addOwnedQxObject(row, `suggestion-${index}`);
        this.#linkedList.add(row);
      });
    }
    this.#linkedPart.setVisibility(this.#links.length ? "visible" : "excluded");
    // The height of the new rows is known only after the layout was calculated
    qx.ui.core.queue.Manager.flush();
    this.#linkedScroll.setHeight(Math.min(this.#linkedList.getSizeHint().height + 2, LinksWindow.#HEIGHT));
    qx.ui.core.queue.Manager.flush();
    this.#linkedScroll.scrollToY(position);
    this.#showFound();
  }

  /**
   * @param {{state: string, note: string}} link
   * @returns {{note: string, isProblem: boolean}}
   */
  #noteOf({ state, note }) {
    const problem = {
      failed: this.tr("The authority file does not answer. The link stays."),
      missing: this.tr("The authority file does not have this entry."),
      no_file: this.tr("None of the authority files here has such identifiers.")
    }[state];
    return { note: state === "loading" && !note ? this.tr("Loading …") : [note, problem].filter(Boolean).join(" · "), isProblem: state === "missing" };
  }

  /**
   * Identifiers for the same in other authority files, that are not linked yet
   *
   * @returns {Array<{pid: string, label: string, from: string}>} `from` is the authority file that says so
   */
  #suggestions() {
    const known = new Set(this.#links.map(({ pid }) => pid));
    const all = this.#links.flatMap(link => link.suggestions.map(({ pid, label }) => ({ pid, label, from: this.#options.fileOf(link.pid) })));
    return all.filter(({ pid }) => !known.has(pid) && known.add(pid));
  }

  /**
   * @param {object} link
   */
  #moveUp(link) {
    const index = this.#links.indexOf(link);
    this.#links.splice(index - 1, 2, link, this.#links[index - 1]);
    this.#showLinks();
  }

  /**
   * @param {object} link
   */
  #remove(link) {
    this.#links = this.#links.filter(other => other !== link);
    this.#showLinks();
  }

  /**
   * @param {{pid: string|null, name: string, rename: string|null}} link
   * @returns {Promise<void>}
   */
  async #rename(link) {
    const isOwn = link.pid === null;
    const question = isOwn ?
      this.tr("Name of the new entry in this library") :
      this.tr("Which name shall this library show? If you leave it empty, it is the one of the authority file.");
    const value = LinksWindow.#nameOf(link);
    const name = await this.#options.dialogs.prompt(question, { value });
    if (name === null || name.trim() === value) {
      return;
    }
    if (!isOwn) {
      link.rename = name.trim();
    } else if (name.trim()) {
      link.name = name.trim();
    }
    this.#showLinks();
  }

  // Search

  /**
   * @returns {Promise<void>}
   */
  async #search() {
    const text = (this.getQxObject("text").getValue() ?? "").trim();
    const source = this.getQxObject("source").getSelection()[0]?.getModel();
    if (!text || !source) {
      return;
    }
    const number = ++this.#searches;
    this.#fillFound([]);
    this.#report(this.tr("Searching …"));
    try {
      const entries = await this.#options.find(source, text);
      if (number === this.#searches && !this.isDisposed()) {
        this.#fillFound(entries);
        this.#report(entries.length ? "" : this.tr("Nothing was found."));
      }
    } catch (error) {
      if (number === this.#searches) {
        this.#report(error.message, true);
      }
    }
  }

  /**
   * @param {Entry[]} entries
   */
  #fillFound(entries) {
    LinksWindow.#empty(this, this.#foundList);
    this.#found = entries.map((entry, index) => {
      const row = new bibliograph.plugins.authorities.EntryRow({ pid: entry.pid, file: this.#options.fileOf(entry.pid) });
      row.describe(entry);
      const button = row.addButton("add", { label: this.tr("Link") }, () => this.#add(entry));
      this.addOwnedQxObject(row, `found-${index}`);
      this.#foundList.add(row);
      return { entry, button };
    });
    this.#showFound();
  }

  /** Shows which of the entries found are linked */
  #showFound() {
    for (const { entry, button } of this.#found) {
      const isLinked = this.#links.some(({ pid }) => pid === entry.pid);
      button.set({ enabled: !isLinked, label: isLinked ? this.tr("Linked") : this.tr("Link") });
    }
  }

  /**
   * Removes the entries of a list, with their object IDs
   *
   * @param {bibliograph.plugins.authorities.LinksWindow} owner
   * @param {qx.ui.container.Composite} list
   */
  static #empty(owner, list) {
    list.removeAll().forEach(row => {
      owner.removeOwnedQxObject(row);
      row.destroy();
    });
  }

  /**
   * @param {string} text
   * @param {boolean} [isError]
   */
  #report(text, isError = false) {
    if (!this.isDisposed()) {
      this.getQxObject("message").set({
        value: qx.bom.String.escape(String(text)),
        textColor: isError ? "invalid" : null,
        visibility: text ? "visible" : "excluded"
      });
    }
  }

  // End

  /**
   * Stores new entries and names, and closes the window. If this fails, the window stays open.
   *
   * @returns {Promise<void>}
   */
  async #save() {
    const { create, rename } = this.#options;
    const links = this.#links;
    for (const link of links) {
      if (link.pid === null) {
        link.pid = (await create(link.name)).pid;
      }
      if (link.rename !== null) {
        await rename(link.pid, link.rename);
        link.name = link.rename;
        link.rename = null;
      }
    }
    const name = links.map(({ name: each }) => each).find(Boolean) ?? "";
    let printed = this.#printed.map(field => (field.getValue() ?? "").trim());
    if (name && !printed.some(Boolean)) {
      // Persons are written as "Family, Given"
      const [family, given = ""] = printed.length > 1 ? name.split(/, (.*)/) : [name];
      printed = [family, given].slice(0, printed.length);
    }
    this.#answer.resolve({ printed, pids: links.map(({ pid }) => pid), name });
    this.close();
  }
}
