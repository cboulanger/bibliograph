/**
 * The client side: a window that shows the selected items in a citation style, to copy them into a text.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.citations.Plugin" })
class Plugin extends bibliograph.Plugin {
  /** The same limit as on the server */
  static MAX_ITEMS = 100;

  /** Setting of the user with the style that was used last */
  static STYLE = "citations.style";

  static DEFAULT_STYLE = "apa";

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  buttons() {
    const { state } = bibliograph.plugins.references.api;
    const cite = this.context.command({
      label: this.tr("Cite"),
      when: { keys: [state.selection], test: ({ selection }) => selection.length > 0 },
      execute: () => this.cite(this.context.get(state.selection))
    });
    return [{ id: "citations", widget: new qx.ui.menu.Button(null, null, cite), order: 16 }];
  }

  /**
   * Shows items in a citation style, until the user closes the window
   *
   * @param {string[]} items their keys
   * @returns {Promise<void>}
   */
  async cite(items) {
    if (items.length > Plugin.MAX_ITEMS) {
      await this.context.dialogs.alert(this.tr("Please select at most %1 items.", Plugin.MAX_ITEMS));
      return;
    }
    const { state, actions } = bibliograph.plugins.preferences.api;
    const library = this.context.get(bibliograph.api.state.library);
    const styles = await this.context.request("list_styles", {}, { signal: this.context.signal });
    const view = new bibliograph.plugins.citations.Window({
      styles,
      style: this.context.get(state.values)[Plugin.STYLE] ?? Plugin.DEFAULT_STYLE,
      format: style => {
        const language = qx.locale.Manager.getInstance().getLanguage();
        return this.context.request("format_items", { library, body: { style, items, language } });
      },
      remember: style => this.context.call(actions.set, { [Plugin.STYLE]: style })
    });
    const page = qx.core.Id.getQxObject("application/workspace/references");
    page.addOwnedQxObject(view, "citations");
    const stop = () => view.close();
    this.context.signal.addEventListener("abort", stop);
    try {
      await view.untilClosed();
    } finally {
      this.context.signal.removeEventListener("abort", stop);
      page.removeOwnedQxObject(view);
      view.destroy();
    }
  }
}
