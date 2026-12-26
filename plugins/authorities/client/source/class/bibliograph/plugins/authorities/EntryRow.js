/**
 * An entry of an authority file: its name, what else is known about it, its identifier, and buttons at the right.
 *
 * Object IDs: `name`, `badge`, `note`, `address`, and those of the buttons.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.authorities.EntryRow", include: [qx.locale.MTranslation] })
class EntryRow extends qx.ui.container.Composite {
  /**
   * @param {{pid: string|null, file: string}} entry the identifier, or null if it does not exist yet, and the name of the
   *   authority file, empty if it is not known
   */
  constructor({ pid, file }) {
    super(new qx.ui.layout.HBox(6));
    this.set({ padding: [6, 8], decorator: "border-bottom" });
    const texts = new qx.ui.container.Composite(new qx.ui.layout.VBox(1));
    const first = new qx.ui.container.Composite(new qx.ui.layout.HBox(8));
    first.add(this.getQxObject("name"), { flex: 1 });
    first.add(this.getQxObject("badge"));
    texts.add(first);
    texts.add(this.getQxObject("note"));
    const last = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    if (file) {
      last.add(new qx.ui.basic.Label(file).set({ font: "small", textColor: "text-muted" }));
    }
    const address = this.getQxObject("address");
    // Identifiers can come from imported files, so nothing but web addresses may be opened
    const isAddress = /^https?:\/\//.test(pid ?? "");
    address.setValue(pid ?? "");
    if (isAddress) {
      address.set({ textColor: "link", cursor: "pointer", toolTipText: this.tr("Open %1", pid) });
      address.addListener("tap", () => window.open(pid, "_blank", "noopener"));
    }
    last.add(address, { flex: 1 });
    texts.add(last);
    this.add(texts, { flex: 1 });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object("name")
  nameLabel() {
    return new qx.ui.basic.Label().set({ font: "bold" });
  }

  /** @returns {qx.ui.basic.Atom} tells that the library shows the name of this entry */
  @qx.decorator.Object()
  badge() {
    return new qx.ui.basic.Atom(this.tr("Name shown")).set({ appearance: "tag", visibility: "excluded" });
  }

  /** @returns {qx.ui.basic.Label} for example dates of life and profession, or why they are missing */
  @qx.decorator.Object()
  note() {
    return new qx.ui.basic.Label().set({ rich: true, visibility: "excluded" });
  }

  /** @returns {qx.ui.basic.Label} the identifier */
  @qx.decorator.Object()
  address() {
    return new qx.ui.basic.Label().set({ font: "small", textColor: "text-muted" });
  }

  /**
   * @param {{name: string, note: string, isProblem?: boolean, isShown?: boolean}} texts plain texts. `isProblem`: the note
   *   tells why something is missing. `isShown`: the library shows this name
   */
  describe({ name, note, isProblem = false, isShown = false }) {
    this.getQxObject("name").set({ value: name, toolTipText: name });
    this.getQxObject("note").set({
      value: qx.bom.String.escape(note),
      textColor: isProblem ? "invalid" : null,
      visibility: note ? "visible" : "excluded"
    });
    this.getQxObject("badge").setVisibility(isShown ? "visible" : "excluded");
  }

  /**
   * Adds a button at the right.
   *
   * @param {string} id
   * @param {{label?: string, icon?: string, toolTip?: string}} look
   * @param {() => unknown} execute
   * @returns {qx.ui.form.Button}
   */
  addButton(id, { label = null, icon = null, toolTip = null }, execute) {
    const button = new qx.ui.form.Button(label, icon).set({ alignY: "middle", allowGrowY: false, toolTipText: toolTip });
    if (!label) {
      button.setAppearance("flat-button");
    }
    button.addListener("execute", execute);
    this.addOwnedQxObject(button, id);
    this.add(button);
    return button;
  }
}
