/**
 * Tells why a value is suggested, and lets the user leave the copies different.
 *
 * Object IDs: `text`, `leave`
 */
@qx.define.Class({ events: { leave: "qx.event.type.Data" }, include: [qx.locale.MTranslation] })
class ReasonCell extends qx.ui.container.Composite {
  #isLeft = false;

  constructor() {
    super(new qx.ui.layout.VBox(4));
    this.setPadding([8, 11]);
    this.add(this.getQxObject("text"));
    this.add(this.getQxObject("leave"));
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  text() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true });
  }

  /** @returns {bibliograph.plugins.locations.TextLink} */
  @qx.define.Object()
  leave() {
    const link = new bibliograph.plugins.locations.TextLink();
    link.addListener("execute", () => this.fireDataEvent("leave", !this.#isLeft));
    return link;
  }

  /**
   * @param {string} text plain text
   * @param {{isLeft: boolean, needsChoice: boolean}} options
   */
  showReason(text, { isLeft, needsChoice }) {
    this.#isLeft = isLeft;
    this.getQxObject("text").set({ value: qx.bom.String.escape(text), textColor: needsChoice ? "invalid" : "text-muted" });
    this.getQxObject("leave").setValue(isLeft ? this.tr("Choose a value") : this.tr("Leave different"));
  }
}
