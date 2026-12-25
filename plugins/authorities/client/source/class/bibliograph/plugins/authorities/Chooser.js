/**
 * A window to find the entry of an authority file that a name stands for.
 *
 * It never chooses an entry by itself, because different persons have the same name. Object IDs: `source`, `text`,
 * `search`, `message`, `list`, `link`, `create`, `rename`, `items` and `cancel`, below
 * `application/workspace/references/authorities`.
 *
 * @typedef {{pid: string, name: string, note: string}} Entry
 */
@qx.decorator.Class({ name: "bibliograph.plugins.authorities.Chooser" })
class Chooser extends qx.ui.window.DetachableWindow {
  #options;

  /** @type {PromiseWithResolvers<Entry|null>} */
  #answer = Promise.withResolvers();

  /** @type {{pid: string, name: string}|null} the entry that the buttons act on */
  #entry = null;

  /** Counts the searches, because an older one can end later */
  #searches = 0;

  /**
   * @param {object} options
   * @param {string} options.text the printed name
   * @param {string|null} options.pid present identifier
   * @param {Array<{id: string, label: string}>} options.sources
   * @param {bibliograph.Context["dialogs"]} options.dialogs
   * @param {(source: string, text: string) => Promise<Entry[]>} options.find
   * @param {(name: string) => Promise<Entry>} options.create adds an entry to the library
   * @param {(pid: string, name: string) => Promise<void>} options.rename changes the name in this library
   * @param {(pid: string) => Promise<void>} options.showItems shows all items with an identifier
   */
  constructor(options) {
    super(qx.locale.Manager.tr("Whom or what does “%1” stand for?", options.text || "…"));
    this.#options = options;
    this.set({
      layout: new qx.ui.layout.VBox(8),
      modal: true,
      showMinimize: false,
      width: 640,
      height: 440,
      contentPadding: 10
    });
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    options.sources.forEach(({ id, label }) => this.getQxObject("source").add(new qx.ui.form.ListItem(label, null, id)));
    this.getQxObject("text").setValue(options.text);
    row.add(this.getQxObject("source"));
    row.add(this.getQxObject("text"), { flex: 1 });
    row.add(this.getQxObject("search"));
    this.add(row);
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("list"), { flex: 1 });
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    ["create", "rename", "items"].forEach(id => buttons.add(this.getQxObject(id)));
    buttons.add(new qx.ui.core.Spacer(), { flex: 1 });
    ["cancel", "link"].forEach(id => buttons.add(this.getQxObject(id)));
    this.add(buttons);
    this.#select(options.pid ? { pid: options.pid, name: options.text } : null, false);

    this.addListener("appear", () => this.center());
    this.addListener("close", () => this.#answer.resolve(null));
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Escape") {
        this.close();
      }
    });
  }

  /**
   * Opens the window, and searches for the name.
   *
   * @returns {Promise<Entry|null>} null if the user closes the window
   */
  ask() {
    this.open();
    this.getQxObject("text").focus();
    if (this.#options.text) {
      this.#search();
    }
    return this.#answer.promise;
  }

  /** @returns {qx.ui.form.SelectBox} the authority file */
  @qx.decorator.Object()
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
  @qx.decorator.Object()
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
  @qx.decorator.Object("search")
  searchButton() {
    return this.#button(this.tr("Search"), () => this.#search());
  }

  /** @returns {qx.ui.basic.Label} what the search has found, or why it has failed */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label("").set({ rich: true });
  }

  /** @returns {qx.ui.form.List} */
  @qx.decorator.Object()
  list() {
    const list = new qx.ui.form.List();
    list.addListener("changeSelection", () => {
      const entry = list.getSelection()[0]?.getModel();
      if (entry) {
        this.#select(entry, true);
      }
    });
    list.addListener("dbltap", () => {
      if (list.getSelection().length) {
        this.#finish(this.#entry);
      }
    });
    return list;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  link() {
    return this.#button(this.tr("Link"), () => this.#finish(this.#entry));
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  cancel() {
    return this.#button(this.tr("Cancel"), () => this.close());
  }

  /** @returns {qx.ui.form.Button} adds an entry for a name that no authority file has */
  @qx.decorator.Object("create")
  createButton() {
    return this.#button(this.tr("New entry"), async () => {
      const { dialogs, create } = this.#options;
      const name = await dialogs.prompt(this.tr("Name of the new entry in this library"), {
        value: this.getQxObject("text").getValue() ?? ""
      });
      if (name) {
        this.#finish(await create(name));
      }
    });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("rename")
  renameButton() {
    return this.#button(this.tr("Rename"), async () => {
      const { dialogs, rename } = this.#options;
      const entry = this.#entry;
      const question = this.tr("Which name shall this library show? If you leave it empty, it is the one of the authority file.");
      const name = await dialogs.prompt(question, { value: entry.name });
      if (name !== null) {
        await rename(entry.pid, name);
        this.#finish({ ...entry, name: name || entry.name });
      }
    });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("items")
  itemsButton() {
    return this.#button(this.tr("Show all items"), async () => {
      const { pid } = this.#entry;
      this.#finish(null);
      await this.#options.showItems(pid);
    });
  }

  /**
   * @param {string} label
   * @param {() => unknown} execute may be asynchronous
   * @returns {qx.ui.form.Button} it shows errors in the window
   */
  #button(label, execute) {
    const button = new qx.ui.form.Button(label);
    button.addListener("execute", async () => {
      try {
        await execute();
      } catch (error) {
        this.#report(error.message, true);
      }
    });
    return button;
  }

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
    const list = this.getQxObject("list");
    list.removeAll().forEach(item => item.destroy());
    this.#report(this.tr("Searching …"));
    try {
      const entries = await this.#options.find(source, text);
      if (number !== this.#searches || this.isDisposed()) {
        return;
      }
      for (const entry of entries) {
        const [name, note, pid] = [entry.name, entry.note, entry.pid].map(part => qx.bom.String.escape(part));
        list.add(new qx.ui.form.ListItem(`<b>${name}</b> ${note}<br><small>${pid}</small>`, null, entry).set({ rich: true }));
      }
      // Never select the first one: only the user knows whether it is the right one
      list.resetSelection();
      this.#report(entries.length ? this.tr("Which one is right?") : this.tr("Nothing was found."));
    } catch (error) {
      if (number === this.#searches) {
        this.#report(error.message, true);
      }
    }
  }

  /**
   * @param {{pid: string, name: string}|null} entry
   * @param {boolean} isNew whether it can be linked
   */
  #select(entry, isNew) {
    this.#entry = entry;
    this.getQxObject("link").setEnabled(isNew);
    this.getQxObject("rename").setEnabled(Boolean(entry));
    this.getQxObject("items").setEnabled(Boolean(entry));
  }

  /**
   * @param {string} text
   * @param {boolean} [isError]
   */
  #report(text, isError = false) {
    if (!this.isDisposed()) {
      this.getQxObject("message").set({ value: qx.bom.String.escape(String(text)), textColor: isError ? "invalid" : null });
    }
  }

  /**
   * @param {Entry|null} entry
   */
  #finish(entry) {
    this.#answer.resolve(entry);
    this.close();
  }
}
