/**
 * The library catalog and the call number in the editor: two fields, or the list of all catalogues if the item has entries
 * for them, see {@link bibliograph.plugins.references.Holdings}.
 *
 * Object IDs: `edit` opens the dialog, `linked-<number>` is the name of a catalogue, see
 * {@link bibliograph.plugins.references.LinkedName}, and `call-number-<number>` its call number. The two fields belong to the
 * page of the editor.
 */
@qx.define.Class({
  events: { edit: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class HoldingsField extends qx.ui.container.Composite {
  #fileOf;

  /** @type {string} what the list shows */
  #shown = "[]";

  /** @type {qx.ui.core.Widget[]} the parts of the list that have an object ID */
  #owned = [];

  #fields = new qx.ui.container.Composite(new qx.ui.layout.HBox(8));
  #list = new qx.ui.container.Composite(new qx.ui.layout.VBox(2)).set({ visibility: "excluded" });

  /**
   * @param {object} options
   * @param {qx.ui.core.Widget} options.catalog the field for the catalogue
   * @param {qx.ui.core.Widget} options.callNumber
   * @param {string} options.label of the field for the call number
   * @param {(pid: string) => string} options.fileOf the name of the authority file to which an identifier belongs
   * @param {boolean} options.editable
   */
  constructor({ catalog, callNumber, label, fileOf, editable }) {
    super(new qx.ui.layout.HBox(4));
    this.#fileOf = fileOf;
    this.#fields.add(catalog, { flex: 1 });
    this.#fields.add(new qx.ui.basic.Label(label).set({ alignY: "middle", buddy: callNumber }));
    this.#fields.add(callNumber, { flex: 1 });
    this.add(this.#fields, { flex: 1 });
    this.add(this.#list, { flex: 1 });
    this.add(this.getQxObject("edit"));
    this.getQxObject("edit").setVisibility(editable ? "visible" : "excluded");
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object("edit")
  editButton() {
    const button = new qx.ui.form.Button("…").set({ toolTipText: this.tr("Catalogs and call numbers"), padding: [0, 6], alignY: "top", height: 30, allowGrowY: false });
    button.addListener("execute", () => this.fireEvent("edit"));
    return button;
  }

  /**
   * @param {bibliograph.plugins.references.Holdings.Holding[]} holdings without any, the fields are shown
   */
  show(holdings) {
    const shown = JSON.stringify(holdings);
    if (shown === this.#shown) {
      return;
    }
    this.#shown = shown;
    this.#owned.forEach(widget => this.removeOwnedQxObject(widget));
    this.#owned = [];
    this.#list.removeAll().forEach(row => row.destroy());
    holdings.forEach(({ name, pid, callNumber }, index) => {
      const linked = new bibliograph.plugins.references.LinkedName(this.#fileOf);
      linked.show(pid ? [pid] : [], name, "");
      linked.setVisibility("visible"); // Also without a link
      const number = new qx.ui.basic.Label(callNumber).set({ alignY: "middle", selectable: true });
      // The same preferred width in all rows, so that the call numbers are below each other
      [linked, number].forEach(widget => widget.set({ width: 200, minWidth: 0, allowGrowX: true }));
      const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(8));
      row.add(linked, { flex: 1 });
      row.add(number, { flex: 1 });
      this.addOwnedQxObject(linked, `linked-${index}`);
      this.addOwnedQxObject(number, `call-number-${index}`);
      this.#owned.push(linked, number);
      this.#list.add(row);
    });
    this.#fields.setVisibility(holdings.length ? "excluded" : "visible");
    this.#list.setVisibility(holdings.length ? "visible" : "excluded");
  }
}
