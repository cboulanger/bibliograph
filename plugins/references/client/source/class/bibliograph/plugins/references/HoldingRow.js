/**
 * One entry of {@link bibliograph.plugins.references.HoldingsDialog}.
 *
 * Object IDs: `name` (the field for the catalogue), `linked` in its place if it is linked, `links` (the button to link it),
 * `call-number` and `remove`.
 */
@qx.define.Class({
  events: { remove: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class HoldingRow extends qx.ui.container.Composite {
  /** What catalogues are for authority files, see `EntityKind` on the server */
  static #KIND = "catalog";

  #holding;
  #linker;

  /**
   * @param {bibliograph.plugins.references.Holdings.Holding} holding
   * @param {bibliograph.plugins.references.Editor.Linker} linker
   */
  constructor(holding, linker) {
    super(new qx.ui.layout.HBox(6));
    this.#holding = holding;
    this.#linker = linker;
    this.set({ padding: [3, 0] });
    this.add(this.getQxObject("name"), { flex: 3 });
    this.add(this.getQxObject("linked"), { flex: 3 });
    this.add(this.getQxObject("links"));
    this.add(this.getQxObject("call-number"), { flex: 2 });
    this.add(this.getQxObject("remove"));
    // The same preferred width in all rows, so that the call numbers are below each other
    ["name", "linked"].forEach(id => this.getQxObject(id).set({ width: 300, minWidth: 0 }));
    this.getQxObject("call-number").setWidth(180);
    this.#showName();
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.define.Object("name")
  nameField() {
    return new qx.ui.form.TextField(this.#holding.name).set({ placeholder: this.tr("Catalog or library") });
  }

  /** @returns {bibliograph.plugins.references.LinkedName} */
  @qx.define.Object()
  linked() {
    return new bibliograph.plugins.references.LinkedName(this.#linker.label);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object("links")
  linksButton() {
    const button = new qx.ui.form.Button("…").set({ toolTipText: this.tr("Link with an authority file"), padding: [0, 6] });
    button.setVisibility(this.#linker.edit ? "visible" : "excluded");
    button.addListener("execute", () => this.#link());
    return button;
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.define.Object("call-number")
  callNumberField() {
    return new qx.ui.form.TextField(this.#holding.callNumber).set({ placeholder: this.tr("Call number") });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object("remove")
  removeButton() {
    const button = new qx.ui.form.Button("×").set({ toolTipText: this.tr("Remove"), padding: [0, 6] });
    button.addListener("execute", () => this.fireEvent("remove"));
    return button;
  }

  /** @returns {bibliograph.plugins.references.Holdings.Holding} what the user has entered */
  getHolding() {
    const text = id => (this.getQxObject(id).getValue() ?? "").trim();
    return { ...this.#holding, name: text("name"), callNumber: text("call-number") };
  }

  /** Lets the user choose the entry of the catalogue. An entry has only one, because each statement has one object */
  async #link() {
    const { name, pid } = this.getHolding();
    const links = await this.#linker.edit({
      printed: [name],
      kind: HoldingRow.#KIND,
      pids: pid ? [pid] : [],
      editable: true,
      isSingle: true
    });
    if (links && !this.isDisposed()) {
      const [printed] = links.printed;
      // The name of the entry, unless the user has written another one
      const chosen = links.pids.length && (!printed || printed === name) ? links.name || printed : printed;
      this.#holding = { ...this.#holding, pid: links.pids[0] ?? null };
      this.getQxObject("name").setValue(chosen);
      this.#showName();
    }
  }

  /** Shows the linked name in place of the field */
  #showName() {
    const { name, pid } = this.getHolding();
    this.getQxObject("linked").show(pid ? [pid] : [], name, "");
    this.getQxObject("name").setVisibility(pid ? "excluded" : "visible");
  }
}
