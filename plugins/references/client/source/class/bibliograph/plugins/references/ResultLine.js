/**
 * Tells what has happened, for example after merging, and offers to undo it.
 *
 * Object IDs: `text`, `undo`
 */
@qx.define.Class({ events: { undo: "qx.event.type.Event" }, include: [qx.locale.MTranslation] })
class ResultLine extends qx.ui.container.Composite {
  #icon = new qx.ui.basic.Image().set({ alignY: "middle" });

  constructor() {
    super(new qx.ui.layout.HBox(8));
    this.set({ padding: [6, 10], decorator: "border-bottom", visibility: "excluded" });
    this.add(this.#icon);
    this.add(this.getQxObject("text"), { flex: 1 });
    this.add(this.getQxObject("undo"));
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  text() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true, allowGrowX: true, alignY: "middle" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  undo() {
    const button = new qx.ui.form.Button(this.tr("Undo")).set({ alignY: "middle" });
    button.addListener("execute", () => this.fireEvent("undo"));
    return button;
  }

  /**
   * @param {string[]} texts plain texts, one for each line
   * @param {{isProblem: boolean, canUndo: boolean}} options
   */
  showResult(texts, { isProblem, canUndo }) {
    this.#icon.set({
      source: isProblem ? "@BootstrapIcons/exclamation-triangle/16" : "@BootstrapIcons/check-lg/16",
      textColor: isProblem ? "invalid" : "text-muted"
    });
    this.getQxObject("text").setValue(texts.map(text => qx.bom.String.escape(text)).join("<br>"));
    this.getQxObject("undo").set({ visibility: canUndo ? "visible" : "excluded", enabled: true });
    this.show();
  }
}
