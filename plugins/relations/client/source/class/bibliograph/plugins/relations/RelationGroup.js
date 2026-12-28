/**
 * Relations of one kind, below a heading that folds them. What is folded is not created.
 *
 * Object IDs are given by the page, because the parts belong to its hierarchy: `getHeading()`, `getLink()`.
 */
@qx.decorator.Class({ events: { toggle: "qx.event.type.Data" } })
class RelationGroup extends qx.ui.container.Composite {
  /** @type {qx.ui.form.Button} */
  #heading;

  /** @type {qx.ui.basic.Label|null} */
  #link = null;

  /**
   * @param {object} options
   * @param {string} options.label the kind of relation
   * @param {string} options.toolTip
   * @param {number|null} options.number of relations, null while it is not known
   * @param {boolean} options.isOpen
   * @param {string} options.acronym of the vocabulary
   * @param {{label: string, show: () => unknown}|null} options.elsewhere another place that shows these relations
   */
  constructor({ label, toolTip, number, isOpen, acronym, elsewhere }) {
    super(new qx.ui.layout.VBox());
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(6).set({ alignY: "middle" })).set({ padding: [4, 8, 0, 0] });
    this.#heading = new qx.ui.form.Button(label, `@BootstrapIcons/chevron-${isOpen ? "down" : "right"}/12`).set({
      appearance: "flat-button",
      font: "bold",
      padding: [2, 4, 2, 0],
      toolTipText: toolTip
    });
    this.#heading.getContentElement().setAttribute("aria-expanded", String(isOpen));
    this.#heading.addListener("execute", () => this.fireDataEvent("toggle", !isOpen));
    line.add(this.#heading);
    if (number !== null) {
      line.add(new qx.ui.basic.Label(String(number)).set({ textColor: "text-muted" }));
    }
    line.add(new qx.ui.core.Spacer(), { flex: 1 });
    if (elsewhere) {
      this.#link = new qx.ui.basic.Label(elsewhere.label).set({ textColor: "link", cursor: "pointer" });
      this.#link.addListener("tap", elsewhere.show);
      line.add(this.#link);
    }
    line.add(new bibliograph.plugins.relations.Badge(acronym));
    this.add(line);
  }

  /** @returns {qx.ui.form.Button} */
  getHeading() {
    return this.#heading;
  }

  /** @returns {qx.ui.basic.Label|null} */
  getLink() {
    return this.#link;
  }
}
