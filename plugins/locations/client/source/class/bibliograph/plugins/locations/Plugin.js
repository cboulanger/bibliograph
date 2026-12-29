/* global AbortController */
/**
 * The client side: the page "Locations" in the editor of `references`.
 *
 * @ignore(AbortController)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static SAME_AS = "http://www.w3.org/2002/07/owl#sameAs";

  /** @type {string|null} key of the item in the editor */
  #key = null;

  /**
   * The last update. It can be undone until the user selects another item
   *
   * @type {{former: object[], notes: object[]}|null}
   */
  #updated = null;

  /** @type {AbortController|null} of the present request */
  #loading = null;

  /**
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget, order: number, isOffered: Function, show: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.editorPages)
  pages() {
    this.page = new bibliograph.plugins.locations.LocationsPage();
    this.page.addListener("appear", () => this.#load());
    this.page.addListener("open", event => this.#open(event.getData()));
    this.page.addListener("update", () => this.#update());
    this.page.addListener("undo", () => this.#undo());
    this.page.addListener("again", () => this.#compareAgain());
    return [
      {
        id: "locations",
        label: this.tr("Locations"),
        widget: this.page,
        order: 20,
        isOffered: () => true, // Folders exist without relations too
        show: item => this.#show(item)
      }
    ];
  }

  /**
   * @returns {Array<{id: string, predicate: string, outgoing: object, incoming: object}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.relations.api.points.folded)
  foldedRelations() {
    const { showPage } = bibliograph.plugins.references.api.actions;
    const link = { label: this.tr("Show in “Locations”"), show: () => this.context.call(showPage, "locations") };
    return [{ id: "locations", predicate: Plugin.SAME_AS, outgoing: link, incoming: link }];
  }

  /**
   * @param {{library: string|null, query: Record<string, unknown>}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.library, bibliograph.plugins.references.api.state.query)
  showPlace({ library, query }) {
    this.page.setCurrent(library, query);
  }

  /**
   * Items can have got copies or other folders, and folders another name, in all libraries
   *
   * @param {{items: string[], many: boolean, folders: boolean, names: boolean}} event
   */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  noticeChange({ items, many, folders, names }) {
    if (items.length || many || folders || names) {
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
   */
  #show(item) {
    const key = item?.key ?? null;
    if (key !== this.#key) {
      this.#key = key;
      this.#updated = null;
      this.page.clear();
    }
    this.#load();
  }

  /**
   * Loads what the page shows. Nothing happens while it is hidden
   *
   * @returns {Promise<void>}
   */
  async #load() {
    this.#loading?.abort();
    const key = this.#key;
    if (!key || !this.page.isSeeable()) {
      return;
    }
    const { signal } = (this.#loading = new AbortController());
    const library = this.context.get(bibliograph.api.state.library);
    try {
      const locations = await this.context.request("list_locations", { library, key }, { signal });
      if (!signal.aborted && !this.context.signal.aborted) {
        this.page.showLocations(locations, (id, name) => this.#nameOf(id, name));
      }
    } catch (error) {
      // The item can have been deleted in the meantime, and the editor tells so
      if (error.code !== "not_found" && !signal.aborted && !this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }

  /**
   * Compares the copies of the item in the editor, and updates them if the user wants it
   *
   * @returns {Promise<void>}
   */
  async #update() {
    const library = this.context.get(bibliograph.api.state.library);
    const key = this.#key;
    const { listAuthorityFiles } = bibliograph.plugins.references.api.actions;
    const dialog = new bibliograph.plugins.locations.UpdateWindow((id, name) => this.#nameOf(id, name));
    const button = this.page.getQxObject("update");
    button.addOwnedQxObject(dialog, "window");
    const closed = Promise.withResolvers();
    let isOpen = true;
    let result = null;
    const stop = () => dialog.close();
    const compare = async () => {
      const [copies, files] = await Promise.all([this.context.request("compare_copies", { library, key }), this.context.call(listAuthorityFiles)]);
      if (isOpen) {
        dialog.showCopies(copies, files);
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
    dialog.addListener("update", event => {
      const body = event.getData().toRequest();
      attempt(async () => {
        dialog.setBusy(true);
        try {
          result = await this.context.request("update_copies", { library, key, body });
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
    if (result && !this.context.signal.aborted && key === this.#key && library === this.context.get(bibliograph.api.state.library)) {
      const { updated, problems, former, notes } = result;
      this.#updated = { former, notes };
      const done = updated || problems.length ? this.trn("1 copy was updated.", "%1 copies were updated.", updated, updated) : this.tr("Saved.");
      this.#showResult([done.toString(), ...problems], { isProblem: problems.length > 0, canUndo: true });
      this.#load(); // Nothing else tells that fields were left different
    }
  }

  /**
   * Restores what the last update has changed
   *
   * @returns {Promise<void>}
   */
  async #undo() {
    const library = this.context.get(bibliograph.api.state.library);
    const key = this.#key;
    const body = this.#updated;
    this.page.getQxObject("updated/undo").setEnabled(false);
    await this.#attempt(async () => {
      const { failed } = await this.context.request("restore_copies", { library, body });
      if (key === this.#key) {
        const text =
          failed.length ? this.tr("These copies stay as they are, because they have changed since then: %1", failed.join("; ")) : this.tr("The update was undone.");
        this.#showResult([text.toString()], { isProblem: failed.length > 0, canUndo: false });
        this.#load();
      }
    });
    this.page.getQxObject("updated/undo").setEnabled(true);
  }

  /**
   * @returns {Promise<void>}
   */
  async #compareAgain() {
    await this.#attempt(async () => {
      await this.context.request("compare_again", { library: this.context.get(bibliograph.api.state.library), key: this.#key });
      this.#load();
    });
  }

  /**
   * @param {string[]} texts
   * @param {{isProblem: boolean, canUndo: boolean}} options
   */
  #showResult(texts, options) {
    this.page.getQxObject("updated").showResult(texts, options);
  }

  /**
   * @param {() => Promise<void>} run
   * @returns {Promise<void>}
   */
  async #attempt(run) {
    try {
      await run();
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }

  /**
   * @param {string} id
   * @param {string} name
   * @returns {string} the name of a library, with its projects if another one has the same name
   */
  #nameOf(id, name) {
    const { libraries, projects } = bibliograph.api.state;
    return bibliograph.api.nameOfLibrary({ libraries: this.context.get(libraries), projects: this.context.get(projects) }, id, name);
  }

  /**
   * Opens a library or folder with the item
   *
   * @param {bibliograph.plugins.locations.LocationsPage.Place} place
   * @returns {Promise<void>}
   */
  async #open({ library, key, query }) {
    const { state, actions } = bibliograph.api;
    const { show, select } = bibliograph.plugins.references.api.actions;
    try {
      // Another library shows all its items, and another folder starts without a selection
      if (library !== this.context.get(state.library)) {
        await this.context.call(actions.openLibrary, library);
      }
      await this.context.call(show, query);
      if (key) {
        await this.context.call(select, [key]);
      }
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
