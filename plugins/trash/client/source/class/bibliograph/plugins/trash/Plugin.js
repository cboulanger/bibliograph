/**
 * The client side: an entry for the trash in the tree of folders, which replaces final deletion.
 *
 * @asset(qx/icon/${qx.icontheme}/16/places/user-trash.png)
 */
@qx.decorator.Class({ name: "bibliograph.plugins.trash.Plugin" })
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.trash.api.state;

  /** The server accepts this many items at once */
  static BATCH_SIZE = 1000;

  /** The entry in the tree of folders. Items can be dropped on it */
  #entries = new qx.data.Array();

  /**
   * @returns {Array<{id: string, entries: qx.data.Array, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.folders.api.points.entries)
  treeEntry() {
    this.context.onStop(() => this.#entries.dispose());
    return [{ id: "trash", entries: this.#entries, order: 100 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.folders.api.points.menu)
  folderActions() {
    const { state } = bibliograph.plugins.trash.api;
    const { editable } = bibliograph.plugins.references.api.state;
    const command = this.context.command({
      label: this.tr("Empty trash"),
      when: { keys: [state.total, editable], test: values => values.editable && values.total > 0 },
      execute: () => this.confirmEmptying()
    });
    return [{ id: "trash-empty", widget: new qx.ui.menu.Button(null, null, command), order: 100 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  itemActions() {
    const { state } = bibliograph.plugins.references.api;
    const command = this.context.command({
      label: this.tr("Restore from the trash"),
      when: {
        keys: [state.query, state.selection, state.editable],
        test: ({ query, selection, editable }) => editable && Boolean(query.trashed) && selection.length > 0
      },
      execute: () => {
        const change = { items: this.context.get(state.selection), trashed: false };
        return this.context.call(bibliograph.plugins.trash.api.actions.move, change);
      }
    });
    return [{ id: "trash-restore", widget: new qx.ui.menu.Button(null, null, command), order: 100 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.location)
  location() {
    this.label = new qx.ui.basic.Label();
    return [{ id: "trash", widget: this.label }];
  }

  /**
   * @param {{library: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<number>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.trash.api.state.total, [
    bibliograph.api.state.library,
    bibliograph.plugins.references.api.state.revision
  ])
  async countItems({ library }, { signal }) {
    return library ? (await this.context.request("describe_trash", { library }, { signal })).total : null;
  }

  /**
   * @param {{info: Record<string, unknown>|null, total: number|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.references.api.state.info,
    bibliograph.plugins.trash.api.state.total
  )
  showEntry({ info, total }) {
    const { state } = bibliograph.plugins.references.api;
    if (!info || total === null) {
      return; // They are being loaded
    }
    const entry = {
      id: "trash",
      label: this.tr("Trash").toString(),
      icon: "icon/16/places/user-trash.png",
      query: { trashed: true },
      count: total,
      drop: {
        accepts: () => this.context.get(state.editable) && !this.context.get(state.query).trashed,
        execute: items => this.#drop(items)
      }
    };
    this.#entries.replace([entry]);
  }

  /**
   * @param {{query: {trashed?: boolean}}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.references.api.state.query)
  showLocation({ query }) {
    this.label.setValue(query.trashed ? `› ${this.tr("Trash")}` : "");
  }

  /**
   * Handles "Delete" of the table. In the trash, items are deleted for good
   *
   * @param {string[]} items
   * @returns {Promise<boolean>} whether they are in the trash now
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.discard)
  async discard(items) {
    if (this.context.get(bibliograph.plugins.references.api.state.query).trashed) {
      return false;
    }
    await this.context.call(bibliograph.plugins.trash.api.actions.move, { items, trashed: true });
    return true;
  }

  /**
   * @param {{items: string[], trashed: boolean}} change
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.trash.api.actions.move)
  async move({ items, trashed }) {
    const { state, actions } = bibliograph.plugins.references.api;
    const library = this.context.get(bibliograph.api.state.library);
    const failed = [];
    for (let start = 0; start < items.length; start += Plugin.BATCH_SIZE) {
      const body = { items: items.slice(start, start + Plugin.BATCH_SIZE), trashed };
      const results = await this.context.request("move_items", { library, body });
      failed.push(...results.filter(({ status }) => status !== "saved"));
    }
    if (library === this.context.get(bibliograph.api.state.library)) {
      const kept = failed.map(({ key }) => key);
      await this.context.call(
        actions.select,
        this.context.get(state.selection).filter(key => kept.includes(key) || !items.includes(key))
      );
    }
    if (failed.length) {
      throw new Error(this.tr("%1 items were not moved: %2", failed.length, failed[0].message).toString());
    }
  }

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.trash.api.actions.empty)
  async empty() {
    const library = this.context.get(bibliograph.api.state.library);
    const { kept } = await this.context.request("empty_trash", { library });
    if (library === this.context.get(bibliograph.api.state.library)) {
      await this.context.call(bibliograph.plugins.references.api.actions.select, []);
    }
    if (kept) {
      throw new Error(this.tr("%1 items were not deleted, because they have changed in the meantime", kept).toString());
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async confirmEmptying() {
    const { state, actions } = bibliograph.plugins.trash.api;
    const question = this.tr("Delete %1 items in the trash for good? This cannot be undone.", this.context.get(state.total));
    if (await this.context.dialogs.confirm(question)) {
      await this.context.call(actions.empty);
    }
  }

  /**
   * @param {string[]} items
   * @returns {Promise<void>}
   */
  async #drop(items) {
    try {
      await this.context.call(bibliograph.plugins.trash.api.actions.move, { items, trashed: true });
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
