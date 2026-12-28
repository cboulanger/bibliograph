/**
 * The progress of the search for the records of many items, beside the number of items below the table.
 *
 * Object IDs: `label` and `cancel`.
 */
@qx.decorator.Class({ events: { cancel: "qx.event.type.Event" }, include: [qx.locale.MTranslation] })
class SearchStatus extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.HBox(6).set({ alignY: "middle" }));
    ["label", "cancel"].forEach(id => this.add(this.getQxObject(id)));
    this.showSearching(null);
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  label() {
    return new qx.ui.basic.Label();
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  cancel() {
    const button = new qx.ui.form.Button(this.tr("Cancel"));
    button.addListener("execute", () => this.fireEvent("cancel"));
    return button;
  }

  /**
   * @param {{done: number, total: number}|null} searching
   */
  showSearching(searching) {
    this.setVisibility(searching ? "visible" : "excluded");
    if (searching) {
      const { done, total } = searching;
      this.getQxObject("label").setValue(total ? this.tr("Finding records: %1 of %2", done, total) : this.tr("Finding records …"));
    }
  }
}
