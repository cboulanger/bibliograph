/**
 * The client side: relations as text, and the permanent addresses of items, which lead to `#item=<library>/<key>`.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  /**
   * @returns {Array<{id: string, widget: qx.ui.form.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.relations.api.points.buttons)
  textButton() {
    const command = this.context.command({ label: this.tr("Edit as Turtle"), right: "edit", execute: () => this.editText() });
    return [{ id: "graph", widget: new qx.ui.form.Button(null, null, command) }];
  }

  /** Opens the item in the address of the page, now and when the address changes */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchAddress() {
    const open = async () => {
      try {
        await this.#openAddress();
      } catch (error) {
        if (!this.context.signal.aborted) {
          await this.context.dialogs.alert(error.message);
        }
      }
    };
    window.addEventListener("hashchange", open, { signal: this.context.signal });
    open();
  }

  /**
   * Lets the user edit the relations of the item in the editor as text
   *
   * @returns {Promise<void>}
   */
  async editText() {
    const { state, actions } = bibliograph.plugins.references.api;
    const item = this.context.get(state.item);
    if (!item) {
      return;
    }
    const { key } = item;
    const library = this.context.get(bibliograph.api.state.library);
    const { text, statements: from } = await this.context.request("write_text", { library, key });
    const read = changed => this.context.request("read_text", { library, key, body: { text: changed } });
    const dialog = new bibliograph.plugins.graph.TextWindow(read);
    qx.core.Id.getQxObject("application/workspace/references").addOwnedQxObject(dialog, "relations-text");
    const stop = () => dialog.cancel();
    this.context.signal.addEventListener("abort", stop);
    const to = await dialog.edit({ text });
    this.context.signal.removeEventListener("abort", stop);
    if (to) {
      await this.context.call(actions.edit, { key, parts: { statements: { from, to } } });
    }
  }

  /**
   * Shows the item that the address of the page names, and removes it from the address, because users go on to others
   *
   * @returns {Promise<void>}
   */
  async #openAddress() {
    const [, library, key] = /^#item=([\w-]+)\/([\w-]+)$/.exec(window.location.hash) ?? [];
    if (!key) {
      return;
    }
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    const { state, actions } = bibliograph.api;
    if (library !== this.context.get(state.library)) {
      await this.context.call(actions.openLibrary, library);
    }
    await this.context.call(bibliograph.plugins.references.api.actions.select, [key]);
  }
}
