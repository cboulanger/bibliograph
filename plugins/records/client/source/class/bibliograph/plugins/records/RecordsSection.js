/**
 * The section "Records in databases" above the relations of an item. It shows with which records the item is linked, and in which
 * database each of them is.
 *
 * Object IDs: `doi`, `record-<number>` with `target`, `compare` and `remove`, `empty`, and `find`.
 *
 * @typedef {{id: string, label: string}} Database
 * @typedef {{address: string, database: Database}} RecordLink
 */
@qx.decorator.Class({
  events: { find: "qx.event.type.Event", compare: "qx.event.type.Data", remove: "qx.event.type.Data" },
  include: [qx.locale.MTranslation]
})
class RecordsSection extends qx.ui.container.Composite {
  #rows = new qx.ui.container.Composite(new qx.ui.layout.VBox());

  /** @type {qx.ui.core.Widget[]} widgets with an object ID that are created again for each item */
  #shown = [];

  constructor() {
    super(new qx.ui.layout.VBox(4));
    this.setPaddingBottom(12);
    this.add(new qx.ui.basic.Label(this.tr("Records in databases")).set({ font: "bold", paddingTop: 6 }));
    this.add(this.#rows);
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    buttons.add(this.getQxObject("find"));
    this.add(buttons);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("find")
  findButton() {
    const button = new qx.ui.form.Button(this.tr("Find records …"));
    button.addListener("execute", () => this.fireEvent("find"));
    return button;
  }

  /**
   * @param {{doi: string, records: RecordLink[], can_search: boolean}} content
   * @param {boolean} editable
   */
  showRecords({ doi, records, can_search: canSearch }, editable) {
    this.clear();
    if (doi) {
      const row = this.#row(doi, this.tr("From the field DOI"));
      row.add(new bibliograph.plugins.relations.Badge("DOI"));
      this.#show(row, "doi");
    }
    records.forEach((record, index) => {
      const row = this.#row(record.address, "");
      const { label } = record.database;
      row.addButton("compare", "@BootstrapIcons/arrow-left-right/14", this.tr("Compare with %1 …", label), () => this.fireDataEvent("compare", record));
      if (editable) {
        row.addButton("remove", "@BootstrapIcons/x-lg/14", this.tr("Remove the link"), () => this.fireDataEvent("remove", record));
      }
      row.add(new bibliograph.plugins.relations.Badge(label));
      this.#show(row, `record-${index}`);
    });
    if (!doi && !records.length) {
      this.#show(new qx.ui.basic.Label(this.tr("No records yet")).set({ textColor: "text-muted" }), "empty");
    }
    this.getQxObject("find").set({
      visibility: editable ? "visible" : "excluded",
      enabled: canSearch,
      toolTipText: canSearch ? null : this.tr("The item needs a DOI, an ISBN or a title.")
    });
  }

  /** Removes what is shown */
  clear() {
    this.#shown.forEach(widget => {
      this.removeOwnedQxObject(widget);
      widget.destroy();
    });
    this.#shown = [];
  }

  /**
   * @param {string} address
   * @param {string} note
   * @returns {bibliograph.plugins.relations.RelationRow}
   */
  #row(address, note) {
    return new bibliograph.plugins.relations.RelationRow({
      label: address.replace(/^https?:\/\//, ""),
      note,
      open: () => window.open(address, "_blank", "noopener"),
      toolTip: this.tr("Open %1", address)
    });
  }

  /**
   * @param {qx.ui.core.Widget} widget
   * @param {string} id
   */
  #show(widget, id) {
    this.addOwnedQxObject(widget, id);
    this.#shown.push(widget);
    this.#rows.add(widget);
  }
}
