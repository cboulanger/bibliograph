/**
 * An item that could be the same as the one in the editor: its label as a link, and what the user can do with it.
 *
 * Object IDs: `tick`, `open`, `note`, `action`. The first and the last one exist only if they are of use.
 */
@qx.define.Class({ events: { open: "qx.event.type.Event", tick: "qx.event.type.Data", action: "qx.event.type.Event" } })
class DuplicateLine extends qx.ui.container.Composite {
  /**
   * @param {object} options plain texts
   * @param {string} options.label of the item
   * @param {string} options.note
   * @param {boolean} [options.isTicked] whether it is ticked at first. Without it, the user cannot tick it
   * @param {string} [options.action] label of a button
   */
  constructor({ label, note, isTicked, action = "" }) {
    super(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    this.setPadding([3, 10, 3, 28]);
    if (isTicked !== undefined) {
      const box = this.getQxObject("tick");
      box.setValue(isTicked);
      box.getContentElement().setAttribute("aria-label", label);
      box.addListener("changeValue", event => this.fireDataEvent("tick", event.getData()));
      this.add(box);
    }
    this.getQxObject("open").setValue(qx.bom.String.escape(label));
    this.add(this.getQxObject("open"));
    this.add(new qx.ui.core.Spacer(), { flex: 1 });
    this.getQxObject("note").setValue(note);
    this.add(this.getQxObject("note"));
    if (action) {
      this.getQxObject("action").setLabel(action);
      this.add(this.getQxObject("action"));
    }
  }

  /** @returns {qx.ui.form.CheckBox} */
  @qx.define.Object()
  tick() {
    return new qx.ui.form.CheckBox().set({ alignY: "middle" });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  open() {
    const link = new qx.ui.basic.Label().set({ rich: true, wrap: true, textColor: "link", cursor: "pointer", focusable: true, alignY: "middle" });
    link.getContentElement().setAttribute("role", "link");
    link.addListener("tap", () => this.fireEvent("open"));
    link.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Enter") {
        this.fireEvent("open");
      }
    });
    return link;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  note() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", alignY: "middle" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  action() {
    const button = new qx.ui.form.Button().set({ alignY: "middle" });
    button.addListener("execute", () => this.fireEvent("action"));
    return button;
  }
}
