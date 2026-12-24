/**
 * The client side: the tree beside the table, and what can be done with folders.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.folders.Plugin" })
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.folders.api.state;

  /** @type {string|null} library whose folders are shown */
  #library = null;

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.sidebar)
  panel() {
    const { state } = bibliograph.plugins.references.api;
    const panel = new qx.ui.container.Composite(new qx.ui.layout.VBox(5)).set({ width: 220 });
    this.tree = new bibliograph.plugins.folders.Tree();
    this.tree.addListener("select", event => {
      const folder = event.getData();
      this.context.call(bibliograph.plugins.references.api.actions.show, folder ? { folder } : {});
    });
    this.tree.addListener("dropItems", event => this.#attempt(() => this.#dropItems(event.getData())));
    this.tree.addListener("dropFolder", event => this.#attempt(() => this.#moveFolder(event.getData())));

    const editable = { keys: [state.editable], test: values => values.editable };
    const isOpen = { keys: [state.editable, state.query], test: values => values.editable && Boolean(values.query.folder) };
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.Flow(4, 4));
    const add = (id, options) => {
      const button = new qx.ui.form.Button(null, null, this.context.command(options));
      buttons.add(button);
      panel.addOwnedQxObject(button, id);
    };
    add("add", { label: this.tr("New folder"), when: editable, execute: () => this.askForFolder() });
    add("rename", { label: this.tr("Rename"), when: isOpen, execute: () => this.askForName() });
    add("delete", { label: this.tr("Delete"), when: isOpen, execute: () => this.confirmRemoval() });
    panel.add(this.tree, { flex: 1 });
    panel.add(buttons);
    panel.addOwnedQxObject(this.tree, "tree");
    // The panel uses the height of the sidebar
    panel.setLayoutProperties({ flex: 1 });
    return [{ id: "folders", widget: panel, order: -10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.toolbar)
  buttons() {
    const { state } = bibliograph.plugins.references.api;
    const command = this.context.command({
      label: this.tr("Remove from folder"),
      when: {
        keys: [state.editable, state.query, state.selection],
        test: ({ editable, query, selection }) => editable && Boolean(query.folder) && selection.length > 0
      },
      execute: () => {
        const { folder } = this.context.get(state.query);
        const change = { items: this.context.get(state.selection), remove: [folder] };
        return this.context.call(bibliograph.plugins.folders.api.actions.changeMembership, change);
      }
    });
    return [{ id: "folders-remove-items", widget: new qx.ui.toolbar.Button(null, null, command) }];
  }

  /**
   * @param {{library: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{key: string, version: number, name: string, parent: string|null}>>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.folders.api.state.folders, [
    bibliograph.api.state.library,
    bibliograph.plugins.folders.api.state.revision
  ])
  loadFolders({ library }, { signal }) {
    return library ? this.context.request("list_folders", { library }, { signal }) : null;
  }

  /**
   * @param {{library: string|null, folders: Array<{key: string}>|null, query: Record<string, unknown>}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.api.state.library,
    bibliograph.plugins.folders.api.state.folders,
    bibliograph.plugins.references.api.state.query
  )
  showFolders({ library, folders, query }) {
    // While the folders are loaded again, the old ones stay
    if (folders || library !== this.#library) {
      this.#library = library;
      const isOther = query.trashed || (query.search && !query.folder);
      this.tree.showFolders(folders ?? [], isOther ? undefined : query.folder ?? null, this.tr("All items").toString());
    }
  }

  /**
   * @param {{key?: string, version?: number, name?: string, parent?: string|null}} change
   * @returns {Promise<string>} the key
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.save)
  async save(change) {
    const [result] = await this.context.request("save_folders", { library: this.#library, body: [change] });
    this.#check([result]);
    return result.key;
  }

  /**
   * @param {{key: string, version: number}} folder
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.remove)
  async remove({ key, version }) {
    this.#check(await this.context.request("delete_folders", { library: this.#library, body: { [key]: version } }));
  }

  /**
   * @param {{items: string[], add?: string[], remove?: string[]}} change
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.changeMembership)
  async changeMembership(change) {
    this.#check(await this.context.request("change_membership", { library: this.#library, body: change }));
  }

  /**
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.reload)
  reload({ set }) {
    set({ revision: this.context.get(bibliograph.plugins.folders.api.state.revision) + 1 });
  }

  /**
   * @param {{library: string, folders: boolean}} event
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  async noticeChange({ library, folders }) {
    if (folders && library === this.#library) {
      await this.context.call(bibliograph.plugins.folders.api.actions.reload);
    }
  }

  /**
   * Changes may have been missed while there was no connection
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async reloadAll() {
    await this.context.call(bibliograph.plugins.folders.api.actions.reload);
  }

  /**
   * Creates a folder in the open one
   *
   * @returns {Promise<void>}
   */
  async askForFolder() {
    const name = await this.context.dialogs.prompt(this.tr("Name of the new folder"));
    if (name) {
      const { folder } = this.context.get(bibliograph.plugins.references.api.state.query);
      await this.context.call(bibliograph.plugins.folders.api.actions.save, { name, parent: folder ?? null });
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async askForName() {
    const { key, version, name: value } = this.#openFolder();
    const name = await this.context.dialogs.prompt(this.tr("New name of the folder"), { value });
    if (name && name !== value) {
      await this.context.call(bibliograph.plugins.folders.api.actions.save, { key, version, name });
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async confirmRemoval() {
    const folder = this.#openFolder();
    const question = this.tr("Delete the folder “%1” and those in it? The items stay in the library.", folder.name);
    if (await this.context.dialogs.confirm(question)) {
      await this.context.call(bibliograph.plugins.folders.api.actions.remove, folder);
      await this.context.call(bibliograph.plugins.references.api.actions.show, {});
    }
  }

  /**
   * @returns {{key: string, version: number, name: string}}
   * @throws {Error} if somebody else has deleted the open folder
   */
  #openFolder() {
    const { folder } = this.context.get(bibliograph.plugins.references.api.state.query);
    return this.#find(folder);
  }

  /**
   * @param {string} key
   * @returns {{key: string, version: number, name: string}}
   */
  #find(key) {
    const found = this.context.get(bibliograph.plugins.folders.api.state.folders)?.find(folder => folder.key === key);
    if (!found) {
      throw new Error(this.tr("This folder does not exist any more").toString());
    }
    return found;
  }

  /**
   * Puts items into a folder. They leave the open folder, unless the user has pressed Ctrl.
   *
   * @param {{items: string[], folder: string, move: boolean}} drop
   * @returns {Promise<void>}
   */
  async #dropItems({ items, folder, move }) {
    const { folder: open } = this.context.get(bibliograph.plugins.references.api.state.query);
    if (open !== folder) {
      const change = { items, add: [folder], remove: move && open ? [open] : [] };
      await this.context.call(bibliograph.plugins.folders.api.actions.changeMembership, change);
    }
  }

  /**
   * @param {{folder: string, parent: string|null}} drop
   * @returns {Promise<void>}
   */
  async #moveFolder({ folder, parent }) {
    const { version } = this.#find(folder);
    await this.context.call(bibliograph.plugins.folders.api.actions.save, { key: folder, version, parent });
  }

  /**
   * @param {Array<{status: string, message: string}>} results
   * @throws {Error} if something was not saved
   */
  #check(results) {
    const problem = results.find(({ status }) => status !== "saved");
    if (problem) {
      throw new Error(problem.message);
    }
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @param {() => Promise<unknown>} run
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
}
