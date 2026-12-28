/**
 * The client side: a window that shows the selected items in a citation style, to copy them into a text.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  /** The same limit as on the server */
  static MAX_ITEMS = 100;

  /** Setting of the user with the style that was used last */
  static STYLE = "citations.style";

  static DEFAULT_STYLE = "apa";

  /** How long the message after copying is visible, in milliseconds */
  static MESSAGE_TIME = 5000;

  /** @type {number|undefined} */
  #timer;

  /**
   * @returns {Array<{id: string, widget: bibliograph.SplitButton, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.toolbar)
  toolbarButtons() {
    this.button = new bibliograph.SplitButton(this.tr("Cite"), "@BootstrapIcons/quote/16");
    return [{ id: "citations", widget: this.button, section: "output" }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  buttons() {
    return [{ id: "citations", widget: this.#createEntry(this.tr("Cite"), items => this.cite(items)), order: 16 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.status)
  status() {
    this.message = new qx.ui.basic.Label("");
    return [{ id: "citations", widget: this.message }];
  }

  /** Fills the menu of the toolbar */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  createMenu() {
    const menu = this.context.fillMenu(bibliograph.plugins.citations.api.points.citeMenu, this.button);
    const entry = (id, label, run) => ({ id: `citations-${id}`, widget: this.#createEntry(label, run) });
    menu.setOwn([
      entry("window", this.tr("Bibliography and references …"), items => this.cite(items)),
      entry("bibliography", this.tr("Copy bibliography"), items => this.copy(items, "bibliography")),
      entry("references", this.tr("Copy references in the text"), items => this.copy(items, "references"))
    ]);
  }

  /**
   * Copies items in the citation style that was used last
   *
   * @param {string[]} items their keys
   * @param {"bibliography"|"references"} part
   * @returns {Promise<void>}
   */
  async copy(items, part) {
    if (await this.#isTooMuch(items)) {
      return;
    }
    const { Clipboard } = bibliograph.plugins.citations;
    const load = async () => {
      const entries = await this.#format(this.#getStyle(), items);
      if (!entries.length) {
        throw new Error(this.tr("There is nothing to cite.").toString());
      }
      return Clipboard.format(entries, part);
    };
    await Clipboard.copy(window, load());
    this.message.setValue(this.tr("Copied."));
    window.clearTimeout(this.#timer);
    this.#timer = window.setTimeout(() => !this.message.isDisposed() && this.message.setValue(""), Plugin.MESSAGE_TIME);
  }

  /**
   * Shows items in a citation style, until the user closes the window
   *
   * @param {string[]} items their keys
   * @returns {Promise<void>}
   */
  async cite(items) {
    if (await this.#isTooMuch(items)) {
      return;
    }
    const { actions } = bibliograph.plugins.preferences.api;
    const styles = await this.context.request("list_styles", {}, { signal: this.context.signal });
    const view = new bibliograph.plugins.citations.Window({
      styles,
      style: this.#getStyle(),
      format: style => this.#format(style, items),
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

  /** @returns {string} ID of the style that the user has chosen last */
  #getStyle() {
    return this.context.get(bibliograph.plugins.preferences.api.state.values)[Plugin.STYLE] ?? Plugin.DEFAULT_STYLE;
  }

  /**
   * @param {string} style
   * @param {string[]} items their keys in the open library
   * @returns {Promise<bibliograph.plugins.citations.Window.Entry[]>}
   */
  #format(style, items) {
    const library = this.context.get(bibliograph.api.state.library);
    const language = qx.locale.Manager.getInstance().getLanguage();
    return this.context.request("format_items", { library, body: { style, items, language } });
  }

  /**
   * @param {string[]} items
   * @returns {Promise<boolean>} true after telling the user that there are too many
   */
  async #isTooMuch({ length }) {
    if (length > Plugin.MAX_ITEMS) {
      await this.context.dialogs.alert(this.tr("Please select at most %1 items.", Plugin.MAX_ITEMS));
    }
    return length > Plugin.MAX_ITEMS;
  }

  /**
   * @param {string} label
   * @param {(items: string[]) => Promise<void>} run receives the selected items
   * @returns {qx.ui.menu.Button}
   */
  #createEntry(label, run) {
    const { selection } = bibliograph.plugins.references.api.state;
    const when = { keys: [selection], test: values => values.selection.length > 0 };
    return new qx.ui.menu.Button(null, null, this.context.command({ label, when, execute: () => run(this.context.get(selection)) }));
  }
}
