/**
 * The client side: an entry for the trash in the sidebar, which replaces final deletion.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.trash.Plugin" })
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.trash.api.state;

  /** The server accepts this many items at once */
  static BATCH_SIZE = 1000;

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.sidebar)
  panel() {
    const { api } = bibliograph.plugins.trash;
    const { state, actions, ITEMS } = bibliograph.plugins.references.api;
    const panel = new qx.ui.container.Composite(new qx.ui.layout.Flow(4, 4)).set({ droppable: true });
    const add = (id, options) => {
      const button = new qx.ui.form.Button(null, null, this.context.command(options));
      panel.add(button);
      panel.addOwnedQxObject(button, id);
      return button;
    };
    this.openButton = add("open", {
      label: this.tr("Trash"),
      when: { keys: [state.info], test: ({ info }) => Boolean(info) },
      execute: () => this.context.call(actions.show, { trashed: true })
    });
    this.restoreButton = add("restore", {
      label: this.tr("Restore"),
      when: { keys: [state.selection, state.editable], test: ({ selection, editable }) => editable && selection.length > 0 },
      execute: () => this.context.call(api.actions.move, { items: this.context.get(state.selection), trashed: false })
    });
    this.emptyButton = add("empty", {
      label: this.tr("Empty trash"),
      when: { keys: [api.state.total, state.editable], test: ({ total, editable }) => editable && total > 0 },
      execute: () => this.confirmEmptying()
    });
    panel.addListener("dragover", event => {
      const { editable, query } = { editable: this.context.get(state.editable), query: this.context.get(state.query) };
      if (!event.supportsType(ITEMS) || !editable || query.trashed) {
        event.preventDefault();
      }
    });
    panel.addListener("drop", async event => {
      try {
        await this.context.call(api.actions.move, { items: event.getData(ITEMS), trashed: true });
      } catch (error) {
        if (!this.context.signal.aborted) {
          await this.context.dialogs.alert(error.message);
        }
      }
    });
    return [{ id: "trash", widget: panel, order: 10 }];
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
   * @param {{total: number|null, query: {trashed?: boolean}}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.trash.api.state.total,
    bibliograph.plugins.references.api.state.query
  )
  show({ total, query }) {
    if (total !== null) {
      this.openButton.setLabel(total ? this.tr("Trash (%1)", total) : this.tr("Trash"));
    }
    const visibility = query.trashed ? "visible" : "excluded";
    this.restoreButton.setVisibility(visibility);
    this.emptyButton.setVisibility(visibility);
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
}
