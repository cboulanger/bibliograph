/**
 * The top of a column in the window "Update copies": the library of a copy, and whether it is changed.
 *
 * Object IDs: `library`, `update` or `locked`, and `all`.
 */
@qx.define.Class({
  events: { update: "qx.event.type.Data", all: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class CopyHeading extends qx.ui.container.Composite {
  /**
   * @param {string} library its name
   * @param {string} label of the item
   * @param {boolean} canEdit
   */
  constructor(library, label, canEdit) {
    super(new qx.ui.layout.VBox(4));
    this.set({ padding: [8, 11], toolTipText: label });
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    line.add(new qx.ui.basic.Image("@BootstrapIcons/collection/14").set({ alignY: "middle" }));
    this.getQxObject("library").setValue(library);
    line.add(this.getQxObject("library"), { flex: 1 });
    this.add(line);
    this.add(this.getQxObject(canEdit ? "update" : "locked"));
    this.add(this.getQxObject("all"));
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  library() {
    return new qx.ui.basic.Label().set({ font: "bold", alignY: "middle" });
  }

  /** @returns {qx.ui.form.CheckBox} */
  @qx.define.Object()
  update() {
    const box = new qx.ui.form.CheckBox(this.tr("Update this copy")).set({ allowGrowX: false, value: true });
    box.addListener("execute", () => this.fireDataEvent("update", box.getValue()));
    return box;
  }

  /** @returns {qx.ui.basic.Atom} */
  @qx.define.Object()
  locked() {
    return new qx.ui.basic.Atom(this.tr("You cannot change it"), "@BootstrapIcons/lock/12").set({ textColor: "text-muted", allowGrowX: false });
  }

  /** @returns {bibliograph.plugins.locations.TextLink} */
  @qx.define.Object()
  all() {
    const link = new bibliograph.plugins.locations.TextLink(this.tr("Take all values from here"));
    link.addListener("execute", () => this.fireEvent("all"));
    return link;
  }
}
