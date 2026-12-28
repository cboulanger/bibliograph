/**
 * What is known about the selected reference, beside the list "Citing".
 *
 * Object IDs: `text`, `similar`, `same`, `different`, `origin`, `forget` and `record`, see
 * {@link bibliograph.plugins.reference_extraction.RecordPane}.
 *
 * @typedef {bibliograph.plugins.citation_links.CitationsPage.Reference} Reference
 */
@qx.decorator.Class({
  events: {
    /** Whether the reference is the similar item */
    decide: "qx.event.type.Data",
    remove: "qx.event.type.Event"
  },
  include: [qx.locale.MTranslation]
})
class Details extends qx.ui.container.Scroll {
  #question = new qx.ui.container.Composite(new qx.ui.layout.VBox(6));
  #box = new qx.ui.container.Composite(new qx.ui.layout.VBox(4)).set({ padding: [10, 14] });

  constructor() {
    super();
    this.setDecorator(null);
    const heading = text => new qx.ui.basic.Label(text).set({ font: "bold", marginTop: 8 });
    this.#box.add(heading(this.tr("As printed")));
    this.#box.add(this.getQxObject("text"));
    this.#question.add(heading(this.tr("Perhaps the same publication")));
    this.#question.add(this.getQxObject("similar"));
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.Flow(6, 6));
    ["same", "different"].forEach(id => buttons.add(this.getQxObject(id)));
    this.#question.add(buttons);
    this.#box.add(this.#question);
    this.#box.add(this.getQxObject("record"));
    this.#box.add(heading(this.tr("Extracted")));
    this.#box.add(this.getQxObject("origin"));
    this.#box.add(this.getQxObject("forget"));
    this.add(this.#box);
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  text() {
    return Details.#label();
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  similar() {
    return Details.#label();
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  origin() {
    return Details.#label();
  }

  /** @returns {bibliograph.plugins.reference_extraction.RecordPane} */
  @qx.decorator.Object()
  record() {
    return new bibliograph.plugins.reference_extraction.RecordPane();
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  same() {
    return this.#decision(this.tr("It is the same"), true);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  different() {
    return this.#decision(this.tr("Not the same"), false);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  forget() {
    const button = new qx.ui.form.Button(this.tr("Remove from the list")).set({ alignX: "left", marginTop: 12 });
    button.addListener("execute", () => this.fireEvent("remove"));
    return button;
  }

  /**
   * @param {Reference} reference
   * @param {boolean} isEditable whether the user can change the item
   */
  showReference({ state, text, places, service, found }, isEditable) {
    const escape = value => qx.bom.String.escape(String(value)).replaceAll("\n", "<br>");
    this.getQxObject("text").setValue(escape(text));
    const date = found && new Date(found).toLocaleDateString(qx.locale.Manager.getInstance().getLanguage(), { dateStyle: "long" });
    const place = places.length ? this.tr("Place: %1", places.join(", ")) : "";
    this.getQxObject("origin").setValue(escape([place, service, date].filter(Boolean).join("\n")));
    this.getQxObject("similar").setValue("…");
    this.#question.setVisibility(state === "similar" ? "visible" : "excluded");
    ["same", "different"].forEach(id => this.getQxObject(id).setEnabled(isEditable));
    this.getQxObject("forget").setVisibility(isEditable && state !== "linked" ? "visible" : "excluded");
  }

  /**
   * @param {string} text the similar item in one line
   */
  showSimilar(text) {
    this.getQxObject("similar").setValue(qx.bom.String.escape(text));
  }

  /**
   * @param {string} label
   * @param {boolean} isSame
   * @returns {qx.ui.form.Button}
   */
  #decision(label, isSame) {
    const button = new qx.ui.form.Button(label);
    button.addListener("execute", () => this.fireDataEvent("decide", isSame));
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  static #label() {
    return new qx.ui.basic.Label().set({ rich: true, selectable: true });
  }
}
