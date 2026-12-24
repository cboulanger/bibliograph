/**
 * The search field in the toolbar. The events have the text that the user has entered; `clear` has none.
 *
 * Object IDs: `text`, `find`, `clear`, `all`, and `window`, see {@link bibliograph.plugins.search.ResultsWindow}.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/edit-clear.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/edit-find.png)
 * @asset(qx/icon/${qx.icontheme}/16/places/folder-remote.png)
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.search.SearchBox",
  events: { find: "qx.event.type.Data", findInAll: "qx.event.type.Data", clear: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class SearchBox extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.HBox(2).set({ alignY: "middle" }));
    ["text", "find", "clear", "all"].forEach(id => this.add(this.getQxObject(id)));
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  text() {
    const field = new qx.ui.form.TextField().set({
      width: 220,
      alignY: "middle",
      allowGrowY: false,
      placeholder: this.tr("Enter search term"),
      toolTipText: this.tr("For example: smith \"open access\" year:1990-1999 -tag:read")
    });
    field.addListener("keypress", event => event.getKeyIdentifier() === "Enter" && this.getQxObject("find").execute());
    return field;
  }

  /** @returns {qx.ui.toolbar.Button} */
  @qx.decorator.Object()
  find() {
    return this.#createButton(this.tr("Search"), "actions/edit-find", () => this.fireDataEvent("find", this.#getText()));
  }

  /** @returns {qx.ui.toolbar.Button} */
  @qx.decorator.Object("clear")
  clearButton() {
    return this.#createButton(this.tr("Clear"), "actions/edit-clear", () => {
      this.getQxObject("text").setValue("");
      this.getQxObject("text").focus();
      this.fireEvent("clear");
    });
  }

  /** @returns {qx.ui.toolbar.Button} */
  @qx.decorator.Object()
  all() {
    const label = this.tr("Search in all libraries");
    return this.#createButton(label, "places/folder-remote", () => this.fireDataEvent("findInAll", this.#getText()));
  }

  /** @returns {bibliograph.plugins.search.ResultsWindow} */
  @qx.decorator.Object("window")
  resultsWindow() {
    return new bibliograph.plugins.search.ResultsWindow();
  }

  /** @returns {string} */
  #getText() {
    return this.getQxObject("text").getValue() ?? "";
  }

  /**
   * @param {string} toolTipText
   * @param {string} icon
   * @param {() => void} execute
   * @returns {qx.ui.toolbar.Button}
   */
  #createButton(toolTipText, icon, execute) {
    const button = new qx.ui.toolbar.Button(toolTipText, `icon/16/${icon}.png`).set({ showFeatures: "icon", toolTipText });
    button.addListener("execute", execute);
    return button;
  }
}
