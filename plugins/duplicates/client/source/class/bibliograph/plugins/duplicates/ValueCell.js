/**
 * A value in the comparison, which the user can choose with a click.
 *
 * Object IDs: `radio`, `text`
 */
@qx.define.Class({ events: { choose: "qx.event.type.Event" }, include: [qx.locale.MTranslation] })
class ValueCell extends qx.ui.container.Composite {
  /**
   * @param {string} text plain text. Empty: there is no value
   * @param {string} name what it is the value of
   */
  constructor(text, name) {
    super(new qx.ui.layout.HBox(8));
    this.set({ padding: [5, 8], margin: 3, cursor: "pointer" });
    const shown = text || this.tr("(empty)").toString();
    this.getQxObject("radio").getContentElement().setAttribute("aria-label", `${name}: ${shown}`);
    this.getQxObject("text").setValue(qx.bom.String.escape(shown));
    this.add(this.getQxObject("radio"));
    this.add(this.getQxObject("text"), { flex: 1 });
    this.isEmpty = !text;
    this.showChosen(false);
    this.addListener("tap", () => this.fireEvent("choose"));
  }

  /** @returns {qx.ui.form.RadioButton} */
  @qx.define.Object()
  radio() {
    const radio = new qx.ui.form.RadioButton().set({ alignY: "top", allowGrowY: false, marginTop: 2 });
    radio.addListener("execute", () => this.fireEvent("choose"));
    return radio;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  text() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true, cursor: "pointer" });
  }

  /**
   * @param {boolean} isChosen
   */
  showChosen(isChosen) {
    this.setBackgroundColor(isChosen ? "background-selected" : null);
    this.getQxObject("text").setTextColor(isChosen ? "text-selected" : this.isEmpty ? "text-muted" : null);
    this.getQxObject("radio").setValue(isChosen);
  }
}
