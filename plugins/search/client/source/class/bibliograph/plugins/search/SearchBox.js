/**
 * The search field in the toolbar. The events have the text that the user has entered; `clear` has none.
 *
 * Object IDs: `text`, `clear`, `find` with the entries of its menu, and `window`, see {@link bibliograph.plugins.search.ResultsWindow}.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/edit-find.png)
 */
@qx.decorator.Class({
  events: { find: "qx.event.type.Data", findInAll: "qx.event.type.Data", clear: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class SearchBox extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.HBox(2).set({ alignY: "middle" }));
    const field = new qx.ui.container.Composite(new qx.ui.layout.Canvas()).set({ alignY: "middle", allowGrowY: false });
    field.add(this.getQxObject("text"), { edge: 0 });
    field.add(this.getQxObject("clear"), { right: 3, top: 3, bottom: 3 });
    this.add(field);
    this.add(this.getQxObject("find"));
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  text() {
    const field = new qx.ui.form.TextField().set({
      width: 230,
      paddingRight: 28,
      liveUpdate: true,
      placeholder: this.tr("Enter search term"),
      toolTipText: this.tr("For example: smith \"open access\" year:1990-1999 -tag:read")
    });
    field.addListener("keypress", event => event.getKeyIdentifier() === "Enter" && this.search());
    return field;
  }

  /** @returns {qx.ui.toolbar.Button} is in the field, while there is a text */
  @qx.decorator.Object("clear")
  clearButton() {
    const button = new qx.ui.toolbar.Button(this.tr("Clear"), "@BootstrapIcons/x-lg/12").set({
      showFeatures: "icon",
      toolTipText: this.tr("Clear"),
      padding: [0, 5],
      marginRight: 0,
      visibility: "hidden"
    });
    this.getQxObject("text").addListener("changeValue", event => button.setVisibility(event.getData() ? "visible" : "hidden"));
    button.addListener("execute", () => {
      this.getQxObject("text").setValue("");
      this.getQxObject("text").focus();
      this.fireEvent("clear");
    });
    return button;
  }

  /** @returns {bibliograph.SplitButton} its menu has other ways to search */
  @qx.decorator.Object()
  find() {
    return new bibliograph.SplitButton(this.tr("Search"), "icon/16/actions/edit-find.png").set({ showFeatures: "icon" });
  }

  /** @returns {bibliograph.plugins.search.ResultsWindow} */
  @qx.decorator.Object("window")
  resultsWindow() {
    return new bibliograph.plugins.search.ResultsWindow();
  }

  /** Searches in what the table shows */
  search() {
    this.fireDataEvent("find", this.#getText());
  }

  /** Searches in all libraries */
  searchInAll() {
    this.fireDataEvent("findInAll", this.#getText());
  }

  /**
   * @param {string|null} library name of the open library
   */
  showLibrary(library) {
    this.getQxObject("text").setPlaceholder(library ? this.tr("Search in %1", library) : this.tr("Enter search term"));
  }

  /** @returns {string} */
  #getText() {
    return this.getQxObject("text").getValue() ?? "";
  }
}
