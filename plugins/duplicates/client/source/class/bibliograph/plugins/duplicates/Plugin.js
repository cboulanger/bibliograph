/* global AbortController */
/**
 * The client side: the page "Duplicates" in the editor of `references`, and an entry for all duplicates of the library in the
 * tree of folders.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/edit-copy.png)
 * @ignore(AbortController)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.duplicates.api.state;

  /** The search waits so long, because users go through the table with the arrow keys, and changes often come in rapid succession */
  static DELAY = 300;

  /** ID of the page that shows how items are connected, if the plugin `locations` is on */
  static LOCATIONS = "locations";

  /** What the table shows if the entry in the tree is selected */
  static QUERY = Object.freeze({ among: "duplicates" });

  /** The entry in the tree of folders. It is missing if the number is not known */
  #entries = new qx.data.Array();

  /** @type {string|null} the library to which the entry belongs */
  #counted = null;

  /** @type {string|null} key of the item in the editor */
  #key = null;

  /** @type {AbortController|null} of the present request */
  #loading = null;

  #editable = false;

  /**
   * The last merger. It can be undone until the user selects another item
   *
   * @type {{library: string, key: string, original: string, former: object[], texts: string[], isProblem: boolean}|null}
   */
  #merged = null;

  /** @type {(number: number) => void} */
  #setNumber = () => {};

  /**
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget, order: number, isOffered: Function, show: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.editorPages)
  pages() {
    this.page = new bibliograph.plugins.duplicates.DuplicatesPage();
    this.page.addListener("open", event => this.#open(event.getData()));
    this.page.addListener("merge", event => this.#merge(event.getData()));
    this.page.addListener("undo", () => this.#undo());
    this.page.addListener("mark", event => this.#mark(event.getData()));
    return [
      {
        id: "duplicates",
        label: this.tr("Duplicates"),
        widget: this.page,
        order: 30,
        isOffered: () => true,
        show: (item, editable, setNumber) => this.#show(item, editable, setNumber)
      }
    ];
  }

  /**
   * @returns {Array<{id: string, entries: qx.data.Array, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.folders.api.points.entries)
  treeEntry() {
    this.context.onStop(() => this.#entries.dispose());
    return [{ id: "duplicates", entries: this.#entries, order: 90 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.location)
  location() {
    this.label = new qx.ui.basic.Label();
    return [{ id: "duplicates", widget: this.label }];
  }

  /**
   * @param {{query: {among?: string}}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.references.api.state.query)
  showLocation({ query }) {
    this.label.setValue(query.among === Plugin.QUERY.among ? `› ${this.tr("Duplicates")}` : "");
  }

  /**
   * @param {{library: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<{total: number|null}>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.duplicates.api.state.overview, [
    bibliograph.api.state.library,
    bibliograph.plugins.references.api.state.revision
  ])
  countItems({ library }, { signal }) {
    return library ? this.context.request("count_duplicates", { library }, { signal }) : null;
  }

  /**
   * While the items are counted again, the old number stays. In a large library, the first time takes seconds
   *
   * @param {{library: string|null, info: Record<string, unknown>|null, overview: {total: number|null}|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.api.state.library,
    bibliograph.plugins.references.api.state.info,
    bibliograph.plugins.duplicates.api.state.overview
  )
  showEntry({ library, info, overview }) {
    if (library !== this.#counted) {
      this.#counted = library;
      this.#entries.removeAll();
    }
    if (!info || !overview) {
      return; // They are being loaded
    }
    const entry = {
      id: "duplicates",
      label: this.tr("Duplicates").toString(),
      icon: "icon/16/actions/edit-copy.png",
      query: Plugin.QUERY,
      count: overview.total
    };
    this.#entries.replace(overview.total === null ? [] : [entry]);
  }

  /**
   * Items in all libraries can have become similar, or not
   *
   * @param {{items: string[], many: boolean}} event
   */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  noticeChange({ items, many }) {
    if (items.length || many) {
      this.#load();
    }
  }

  /** Changes may have been missed while there was no connection */
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  reload() {
    this.#load();
  }

  /**
   * @param {{key: string}|null} item
   * @param {boolean} editable
   * @param {(number: number) => void} setNumber
   */
  #show(item, editable, setNumber) {
    this.#editable = editable;
    this.#setNumber = setNumber;
    const key = item?.key ?? null;
    if (key !== this.#key) {
      this.#key = key;
      this.page.clear();
      if (key) {
        this.page.showMessage(this.tr("Searching …"));
        if (key === this.#merged?.key) {
          this.#showMerged();
        } else {
          this.#merged = null;
        }
      }
    }
    this.#load();
  }

  /**
   * Searches also while the page is hidden, because its label shows the number
   *
   * @returns {Promise<void>}
   */
  async #load() {
    this.#loading?.abort();
    const key = this.#key;
    if (!key) {
      return;
    }
    const { signal } = (this.#loading = new AbortController());
    const isOver = () => signal.aborted || this.context.signal.aborted;
    await new Promise(resolve => window.setTimeout(resolve, bibliograph.plugins.duplicates.Plugin.DELAY));
    if (isOver()) {
      return;
    }
    const { state } = bibliograph.api;
    try {
      const duplicates = await this.context.request("list_duplicates", { library: this.context.get(state.library), key }, { signal });
      if (isOver()) {
        return;
      }
      const known = { libraries: this.context.get(state.libraries), projects: this.context.get(state.projects) };
      this.page.showDuplicates(duplicates, {
        nameOf: (id, name) => bibliograph.api.nameOfLibrary(known, id, name),
        linkedPlace: this.#linkedPlace(),
        canMerge: this.#editable
      });
      this.#setNumber(duplicates.entries.filter(({ group }) => ["probable", "possible"].includes(group)).length);
    } catch (error) {
      if (!isOver()) {
        this.page.showMessage(error.message);
        this.#setNumber(0);
      }
    }
  }

  /**
   * @returns {{label: string, show: () => unknown}|null} the page that shows how items are connected
   */
  #linkedPlace() {
    const { points, actions } = bibliograph.plugins.references.api;
    const { LOCATIONS } = bibliograph.plugins.duplicates.Plugin;
    const page = this.context.collect(points.editorPages).find(({ id }) => id === LOCATIONS);
    return page ? { label: this.tr("Show in “%1”", page.label), show: () => this.context.call(actions.showPage, LOCATIONS) } : null;
  }

  /**
   * @param {{items: bibliograph.plugins.duplicates.DuplicatesPage.Target[], areDifferent: boolean}} decision
   * @returns {Promise<void>}
   */
  async #mark({ items, areDifferent }) {
    const body = { items: items.map(({ library, key }) => ({ library, key })), are_different: areDifferent };
    try {
      // The event about the change loads the list again
      await this.context.request("mark_difference", { library: this.context.get(bibliograph.api.state.library), key: this.#key, body });
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }

  /**
   * Compares items with the one in the editor, and merges them if the user wants it
   *
   * @param {bibliograph.plugins.duplicates.DuplicatesPage.Target[]} others
   * @returns {Promise<void>}
   */
  async #merge(others) {
    const library = this.context.get(bibliograph.api.state.library);
    const key = this.#key;
    const known = { libraries: this.context.get(bibliograph.api.state.libraries), projects: this.context.get(bibliograph.api.state.projects) };
    const nameOf = (id, name) => bibliograph.api.nameOfLibrary(known, id, name);
    const dialog = new bibliograph.plugins.duplicates.MergeWindow(others.length + 1, nameOf);
    const button = this.page.getQxObject("merge");
    button.addOwnedQxObject(dialog, "window");
    const closed = Promise.withResolvers();
    let isOpen = true;
    let merged = null;
    const stop = () => dialog.close();
    const compare = async () => {
      const items = others.map(each => ({ library: each.library, key: each.key }));
      const [comparison, files] = await Promise.all([
        this.context.request("compare_items", { library, key, body: { items } }),
        this.context.call(bibliograph.plugins.references.api.actions.listAuthorityFiles)
      ]);
      if (isOpen) {
        dialog.showComparison(comparison, files);
      }
    };
    const attempt = async run => {
      try {
        await run();
      } catch (error) {
        if (isOpen) {
          dialog.showMessage(error.message, true);
        }
      }
    };
    dialog.addListener("close", () => closed.resolve());
    dialog.addListener("merge", event => {
      const plan = event.getData();
      attempt(async () => {
        dialog.setBusy(true);
        try {
          const result = await this.context.request("merge_items", { library, key, body: plan.toRequest() });
          merged = { library, key: plan.getKeptKey(), original: key, former: result.former, ...this.#describe(result) };
          dialog.close();
        } catch (error) {
          if (isOpen && error.code === "conflict") {
            await compare();
          }
          throw error;
        } finally {
          dialog.setBusy(false);
        }
      });
    });
    this.context.signal.addEventListener("abort", stop);
    this.context.dialogs.place(dialog); // The page can be in a browser window
    dialog.open();
    attempt(compare);
    await closed.promise;
    isOpen = false;
    this.context.signal.removeEventListener("abort", stop);
    button.removeOwnedQxObject(dialog);
    // The event that has closed it is not over yet
    qx.event.Timer.once(dialog.destroy, dialog, 0);
    if (merged && !this.context.signal.aborted) {
      await this.#showResult(merged);
    }
  }

  /**
   * @param {{libraries: Array<{name: string, trashed: number, problem: string}>, related: number}} result
   * @returns {{texts: string[], isProblem: boolean}}
   */
  #describe({ libraries, related }) {
    const trashed = libraries.reduce((total, each) => total + each.trashed, 0);
    const problems = libraries.filter(({ problem }) => problem).map(({ name, problem }) => this.tr("%1 was not changed completely: %2", name, problem).toString());
    const done = [
      problems.length ? "" : this.tr("Merged."),
      trashed && this.trn("1 item is in the trash.", "%1 items are in the trash.", trashed, trashed),
      related && this.tr("%1 items in different libraries are related to each other.", related)
    ];
    return { texts: [done.filter(Boolean).join(" "), ...problems].filter(Boolean), isProblem: problems.length > 0 };
  }

  /** Shows what was merged if the item that remains is in the editor */
  #showMerged() {
    const { library, key, texts, isProblem, former } = this.#merged;
    if (key === this.#key && library === this.context.get(bibliograph.api.state.library)) {
      this.page.getQxObject("merged").showResult(texts, { isProblem, canUndo: former.length > 0 });
    }
  }

  /**
   * Shows the result of a merger, with the item that remains in the editor. The other one can be in the trash
   *
   * @param {{library: string, key: string, original: string, former: object[], texts: string[], isProblem: boolean}} merged
   * @returns {Promise<void>}
   */
  async #showResult(merged) {
    this.#merged = merged;
    if (merged.key !== this.#key) {
      // The result appears as soon as the editor shows this item
      await this.context.call(bibliograph.plugins.references.api.actions.select, [merged.key]);
    }
    this.#showMerged();
  }

  /**
   * Undoes the last merger
   *
   * @returns {Promise<void>}
   */
  async #undo() {
    const { library, original, former } = this.#merged;
    this.page.getQxObject("merged/undo").setEnabled(false);
    try {
      const { failed } = await this.context.request("separate_items", { library, body: { former } });
      const text =
        failed.length ? this.tr("These items stay as they are, because they have changed since then: %1", failed.join("; ")) : this.tr("The merger was undone.");
      await this.#showResult({ library, key: original, original, former: [], texts: [text.toString()], isProblem: failed.length > 0 });
    } catch (error) {
      if (!this.context.signal.aborted) {
        this.page.getQxObject("merged/undo").setEnabled(true);
        await this.context.dialogs.alert(error.message);
      }
    }
  }

  /**
   * Shows an item in the table and in the editor
   *
   * @param {bibliograph.plugins.duplicates.DuplicatesPage.Target} item
   * @returns {Promise<void>}
   */
  async #open({ library, key }) {
    const { state, actions } = bibliograph.api;
    const { select } = bibliograph.plugins.references.api.actions;
    try {
      if (library !== this.context.get(state.library)) {
        await this.context.call(actions.openLibrary, library);
      }
      await this.context.call(select, [key]);
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
