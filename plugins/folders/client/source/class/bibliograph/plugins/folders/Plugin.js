/**
 * The client side: the tree beside the table, and what can be done with folders.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.folders.Plugin" })
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.folders.api.state;

  /** @type {string|null} library whose folders are shown */
  #library = null;

  /** @type {Array<{id: string, label: string, query: Record<string, unknown>}>} what other plugins add to the tree */
  #entries = [];

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.sidebar)
  panel() {
    const { state, actions } = bibliograph.plugins.references.api;
    this.panel = new bibliograph.plugins.folders.Panel();
    this.tree = this.panel.getQxObject("tree");
    this.tree.addListener("select", event => this.#attempt(() => this.context.call(actions.show, event.getData())));
    this.tree.addListener("dropItems", event => this.#attempt(() => this.#dropItems(event.getData())));
    this.tree.addListener("dropFolder", event => this.#attempt(() => this.#moveFolder(event.getData())));

    const editable = { keys: [state.editable], test: values => values.editable };
    const isOpen = { keys: [state.editable, state.query], test: values => values.editable && Boolean(values.query.folder) };
    const connect = (id, options) => this.panel.getQxObject(`toolbar/${id}`).setCommand(this.context.command(options));
    connect("add", { when: editable, execute: () => this.askForFolder() });
    connect("delete", { when: isOpen, execute: () => this.confirmRemoval() });
    connect("reload", { execute: () => this.context.call(bibliograph.plugins.folders.api.actions.reload) });
    // The panel uses the height of the sidebar
    this.panel.setLayoutProperties({ flex: 1 });
    return [{ id: "folders", widget: this.panel, order: -10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.folders.api.points.menu)
  folderActions() {
    const { state } = bibliograph.plugins.references.api;
    const add = this.context.command({
      label: this.tr("New folder at the top"),
      when: { keys: [state.editable], test: ({ editable }) => editable },
      execute: () => this.askForFolder(true)
    });
    const rename = this.context.command({
      label: this.tr("Rename folder"),
      when: { keys: [state.editable, state.query], test: ({ editable, query }) => editable && Boolean(query.folder) },
      execute: () => this.askForName()
    });
    return [
      { id: "folders-add-top", widget: new qx.ui.menu.Button(null, null, add), order: -10 },
      { id: "folders-rename", widget: new qx.ui.menu.Button(null, null, rename), order: -10 }
    ];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  itemActions() {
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
    return [{ id: "folders-remove-items", widget: new qx.ui.menu.Button(null, null, command) }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.location)
  location() {
    this.path = new qx.ui.basic.Label();
    return [{ id: "folders", widget: this.path, order: -10 }];
  }

  /** Shows what other plugins contribute */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchContributions() {
    const { points } = bibliograph.plugins.folders.api;
    const menu = this.panel.getQxObject("toolbar/menu");
    this.context.fill(points.menu, menu, { container: menu.getMenu() });
    let stop = () => {};
    this.context.watch(points.entries, contributions => {
      stop();
      const update = () => {
        this.#entries = contributions.flatMap(({ entries }) => entries.toArray());
        this.#showTree();
      };
      const listeners = contributions.map(({ entries }) => [entries, entries.addListener("change", update)]);
      stop = () => listeners.forEach(([entries, id]) => entries.isDisposed() || entries.removeListenerById(id));
      update();
    });
    this.context.onStop(() => stop());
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
   * Counts again when the folders have been loaded or items have changed
   *
   * @param {{library: string|null, folders: Array<{key: string}>|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<{total: number, folders: Record<string, number>}>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.folders.api.state.counts, [
    bibliograph.api.state.library,
    bibliograph.plugins.folders.api.state.folders,
    bibliograph.plugins.references.api.state.revision
  ])
  countItems({ library, folders }, { signal }) {
    return library && folders ? this.context.request("count_items", { library }, { signal }) : null;
  }

  /**
   * @param {{library: string|null, folders: Array<{key: string}>|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.api.state.library,
    bibliograph.plugins.folders.api.state.folders,
    bibliograph.plugins.references.api.state.query
  )
  showFolders({ library, folders }) {
    // While the folders are loaded again, the old ones stay
    if (folders || library !== this.#library) {
      this.#library = library;
      this.#showTree();
    }
  }

  /**
   * @param {{library: string|null, counts: {total: number, folders: Record<string, number>}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.library, bibliograph.plugins.folders.api.state.counts)
  showCounts({ library, counts }) {
    if (counts || library !== this.#library) {
      this.tree.showCounts(counts?.total ?? 0, counts?.folders ?? {});
    }
  }

  /**
   * Shows the folders and the entries of other plugins, and where the user is
   */
  #showTree() {
    const query = this.context.get(bibliograph.plugins.references.api.state.query);
    const folders = this.context.get(bibliograph.plugins.folders.api.state.folders) ?? [];
    const names = [];
    for (let key = query.folder; key;) {
      const folder = folders.find(each => each.key === key);
      names.unshift(folder?.name);
      key = folder?.parent;
    }
    this.path.setValue(names.filter(Boolean).map(name => `› ${name}`).join(" "));
    this.tree.showContent(folders, this.#entries, query, this.tr("All items").toString());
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
   * @param {boolean} [atTop] creates it beside the uppermost folders instead
   * @returns {Promise<void>}
   */
  async askForFolder(atTop = false) {
    const name = await this.context.dialogs.prompt(this.tr("Name of the new folder"));
    if (name) {
      const { folder } = this.context.get(bibliograph.plugins.references.api.state.query);
      await this.context.call(bibliograph.plugins.folders.api.actions.save, { name, parent: (atTop ? null : folder) ?? null });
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
