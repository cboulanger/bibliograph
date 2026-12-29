/**
 * The top of a column in the comparison: the library of an item, and what happens to it.
 *
 * Object IDs: `library`, `keep`, `take`, `state`. Only one of the last three exists, besides `take` for an item that is kept.
 */
@qx.define.Class({
  events: { keep: "qx.event.type.Event", take: "qx.event.type.Data" },
  include: [qx.locale.MTranslation]
})
class ItemHeading extends qx.ui.container.Composite {
  /**
   * @param {string} library its name
   * @param {string} label of the item
   * @param {{canEdit: boolean, canKeep: boolean, canTake: boolean}} options whether the user can change the library, choose which of
   *   its items remains, and whether it gets the chosen values
   */
  constructor(library, label, { canEdit, canKeep, canTake }) {
    super(new qx.ui.layout.VBox(4));
    this.setPadding([8, 11]);
    this.canTake = canTake;
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    line.add(new qx.ui.basic.Image("@BootstrapIcons/collection/14").set({ alignY: "middle" }));
    this.getQxObject("library").setValue(library);
    line.add(this.getQxObject("library"), { flex: 1 });
    this.add(line);
    this.setToolTipText(label);
    if (canKeep) {
      this.add(this.getQxObject("keep"));
    }
    if (canTake) {
      this.add(this.getQxObject("take"));
    }
    if (!canEdit) {
      this.getQxObject("state").set({ label: this.tr("Stays as it is"), icon: "@BootstrapIcons/lock/12" });
      this.add(this.getQxObject("state"));
    } else if (!canKeep && !canTake) {
      this.getQxObject("state").setLabel(this.tr("Gets the chosen values"));
      this.add(this.getQxObject("state"));
    }
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  library() {
    return new qx.ui.basic.Label().set({ font: "bold", alignY: "middle" });
  }

  /** @returns {qx.ui.form.RadioButton} */
  @qx.define.Object()
  keep() {
    const radio = new qx.ui.form.RadioButton().set({ allowGrowX: false });
    radio.addListener("execute", () => this.fireEvent("keep"));
    return radio;
  }

  /** @returns {qx.ui.form.CheckBox} */
  @qx.define.Object()
  take() {
    const box = new qx.ui.form.CheckBox(this.tr("Take over the values")).set({ allowGrowX: false });
    box.addListener("execute", () => this.fireDataEvent("take", box.getValue()));
    return box;
  }

  /** @returns {qx.ui.basic.Atom} */
  @qx.define.Object()
  state() {
    return new qx.ui.basic.Atom().set({ textColor: "text-muted", allowGrowX: false });
  }

  /**
   * @param {boolean} isKept
   * @param {boolean} takesOver
   */
  showDecision(isKept, takesOver) {
    this.getQxObject("keep").set({ value: isKept, label: isKept ? this.tr("Keep this item") : this.tr("Into the trash") });
    this.getQxObject("take").setValue(takesOver);
    if (this.canTake) {
      this.getQxObject("take").setVisibility(isKept ? "visible" : "excluded");
    }
  }
}
