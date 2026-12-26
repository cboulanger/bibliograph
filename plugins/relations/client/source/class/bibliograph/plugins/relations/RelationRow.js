/**
 * One relation: what is at the other end, more about it in a second line, and buttons at the right.
 *
 * Object IDs: `target`, `note`, and those of the buttons.
 */
@qx.decorator.Class({ include: [qx.locale.MTranslation] })
class RelationRow extends qx.ui.container.Composite {
  /**
   * @param {{label: string, note: string, isProblem?: boolean, open?: (() => unknown)|null, toolTip?: string}} content plain
   *   texts. `open` is called for a click on the label
   */
  constructor({ label, note, isProblem = false, open = null, toolTip = "" }) {
    super(new qx.ui.layout.HBox(6));
    this.set({ padding: [4, 8], decorator: "border-bottom" });
    const texts = new qx.ui.container.Composite(new qx.ui.layout.VBox(1));
    const target = this.getQxObject("target");
    target.set({ value: qx.bom.String.escape(label), toolTipText: toolTip || null });
    if (isProblem) {
      target.setTextColor("text-muted");
    } else if (open) {
      target.set({ textColor: "link", cursor: "pointer" });
      target.addListener("tap", open);
    }
    texts.add(target);
    this.getQxObject("note").set({ value: qx.bom.String.escape(note), visibility: note ? "visible" : "excluded" });
    texts.add(this.getQxObject("note"));
    this.add(texts, { flex: 1 });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  target() {
    return new qx.ui.basic.Label().set({ rich: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  note() {
    return new qx.ui.basic.Label().set({ rich: true, font: "small", textColor: "text-muted" });
  }

  /**
   * Adds a button at the right.
   *
   * @param {string} id
   * @param {string} icon
   * @param {string} toolTip
   * @param {() => unknown} execute
   */
  addButton(id, icon, toolTip, execute) {
    const button = new qx.ui.form.Button(null, icon).set({ alignY: "middle", allowGrowY: false, toolTipText: toolTip });
    button.setAppearance("flat-button");
    button.addListener("execute", execute);
    this.addOwnedQxObject(button, id);
    this.add(button);
  }
}
