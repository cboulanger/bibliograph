/**
 * A folded list of the packages that a plugin needs. The header tells how many there are, and shows and hides them.
 *
 * Object IDs: `header` and `rows`.
 *
 * @typedef {{name: string, note: string|qx.locale.LocalizedString, isUnmet: boolean}} Package `name` can contain the
 *   version that is needed
 */
@qx.decorator.Class()
class PackageList extends qx.ui.container.Composite {
  /** @type {Package[]} */
  #packages;

  /**
   * @param {Package[]} packages at least one
   */
  constructor(packages) {
    super(new qx.ui.layout.VBox(4));
    this.#packages = packages;
    this.add(this.getQxObject("header"));
    this.add(this.getQxObject("rows"));
    this.setOpen(false);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  header() {
    const { length } = this.#packages;
    const unmet = this.#packages.filter(({ isUnmet }) => isUnmet).length;
    const count = this.trn("1 package", "%1 packages", length, length);
    const label = unmet ? this.tr("%1, problems with %2", count, unmet) : count;
    const button = new qx.ui.form.Button(label).set({ appearance: "toolbar-button", allowGrowX: false, alignX: "left" });
    if (unmet) {
      button.setTextColor("invalid");
    }
    button.addListener("execute", () => this.setOpen(!this.isOpen()));
    return button;
  }

  /** @returns {qx.ui.container.Composite} */
  @qx.decorator.Object()
  rows() {
    const layout = new qx.ui.layout.Grid(16, 4);
    layout.setColumnFlex(1, 1);
    const rows = new qx.ui.container.Composite(layout).set({ paddingLeft: 8 });
    this.#packages.forEach(({ name, note, isUnmet }, row) => {
      rows.add(new qx.ui.basic.Label(name).set({ selectable: true }), { row, column: 0 });
      rows.add(new qx.ui.basic.Label(note).set({ textColor: isUnmet ? "invalid" : "text-muted" }), { row, column: 1 });
    });
    return rows;
  }

  /** @returns {boolean} */
  isOpen() {
    return !this.getQxObject("rows").isExcluded();
  }

  /**
   * @param {boolean} isOpen
   */
  setOpen(isOpen) {
    this.getQxObject("rows").setVisibility(isOpen ? "visible" : "excluded");
    const header = this.getQxObject("header");
    header.setIcon(`@BootstrapIcons/chevron-${isOpen ? "down" : "right"}/12`);
    header.getContentElement().setAttribute("aria-expanded", String(isOpen));
  }
}
