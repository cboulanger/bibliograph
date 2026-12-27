/**
 * The client side: buttons to copy items and to paste them in another folder or library.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.clipboard.api.state;

  /** Longer lists of problems do not fit on the screen */
  static SHOWN_PROBLEMS = 10;

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  buttons() {
    const { api } = bibliograph.plugins.clipboard;
    const { state } = bibliograph.plugins.references.api;
    const copy = this.context.command({
      label: this.tr("Copy"),
      when: { keys: [state.selection], test: ({ selection }) => selection.length > 0 },
      execute: () => this.context.call(api.actions.copy, this.context.get(state.selection))
    });
    const paste = this.context.command({
      label: this.tr("Paste"),
      when: {
        keys: [api.state.content, api.state.progress, bibliograph.api.state.library, state.editable, state.query],
        // Within a library, items can only be added to a folder
        test: ({ content, progress, library, editable, query }) =>
          Boolean(content) && !progress && editable && !query.trashed && (content.library !== library || Boolean(query.folder))
      },
      execute: () => this.pasteAndReport()
    });
    return [
      { id: "clipboard-copy", widget: new qx.ui.menu.Button(null, null, copy), order: 10 },
      { id: "clipboard-paste", widget: new qx.ui.menu.Button(null, null, paste), order: 10 }
    ];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.status)
  status() {
    const label = new qx.ui.basic.Label();
    this.context.bind(bibliograph.plugins.clipboard.api.state.progress, label, "value");
    return [{ id: "clipboard", widget: label }];
  }

  /**
   * @param {string[]} items
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.clipboard.api.actions.copy)
  copy(items, { set }) {
    set({ content: { library: this.context.get(bibliograph.api.state.library), items } });
  }

  /**
   * @returns {Promise<{library: string, copied: number, problems: string[], more_problems: number}|null>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.clipboard.api.actions.paste)
  async paste() {
    const { content } = bibliograph.plugins.clipboard.api.state;
    const { library: source, items } = this.context.get(content);
    const library = this.context.get(bibliograph.api.state.library);
    const { folder } = this.context.get(bibliograph.plugins.references.api.state.query);
    if (source === library) {
      const change = { items, add: folder ? [folder] : [] };
      await this.context.call(bibliograph.plugins.folders.api.actions.changeMembership, change);
      return null;
    }
    const target = { source, items, library, folder: folder ?? null };
    return this.context.call(bibliograph.plugins.clipboard.api.actions.copyTo, target);
  }

  /**
   * @param {{source: string, items: string[], library: string, folder: string|null}} target
   * @param {{set: Function}} helpers
   * @returns {Promise<{library: string, copied: number, problems: string[], more_problems: number}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.clipboard.api.actions.copyTo)
  async copyTo({ source, items, library, folder }, { set }) {
    set({ progress: this.tr("Copying …").toString() });
    try {
      const body = { library: source, items, folder };
      const { job } = await this.context.request("copy_items", { library, body });
      return await this.context.waitForJob(job, ({ done, total }) => {
        if (total) {
          set({ progress: this.tr("Copying: %1 of %2", done, total).toString() });
        }
      });
    } finally {
      if (!this.context.signal.aborted) {
        set({ progress: "" });
      }
    }
  }

  /**
   * Items that are dropped on another library in the tree are copied there
   *
   * @returns {Array<{id: string, accepts: () => boolean, execute: (target: object) => Promise<void>}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.folders.api.points.copying)
  dropping() {
    const { api } = bibliograph.plugins.clipboard;
    return [
      {
        id: "clipboard",
        accepts: () => !this.context.get(api.state.progress),
        execute: async target => this.#report(await this.context.call(api.actions.copyTo, target))
      }
    ];
  }

  /**
   * @returns {Promise<void>}
   */
  async pasteAndReport() {
    await this.#report(await this.context.call(bibliograph.plugins.clipboard.api.actions.paste));
  }

  /**
   * Tells what was lost
   *
   * @param {{copied: number, problems: string[], more_problems: number}|null} result
   * @returns {Promise<void>}
   */
  async #report(result) {
    if (result?.problems.length) {
      const shown = result.problems.slice(0, Plugin.SHOWN_PROBLEMS);
      const more = result.problems.length - shown.length + result.more_problems;
      const lines = [this.tr("%1 items were copied, with these problems:", result.copied), "", ...shown];
      await this.context.dialogs.alert([...lines, more ? this.tr("… and %1 more", more) : ""].join("\n"));
    }
  }
}
