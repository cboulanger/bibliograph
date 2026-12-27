/**
 * One tag, with a button to delete it. The owner decides what the button does.
 *
 * Object IDs: `remove`
 */
@qx.decorator.Class({ include: [qx.locale.MTranslation] })
class TagBadge extends qx.ui.container.Composite {
  /**
   * @param {string} tag
   * @param {boolean} editable otherwise there is no button
   */
  constructor(tag, editable) {
    super(new qx.ui.layout.HBox(2));
    this.set({ appearance: "tag", toolTipText: tag });
    // A long tag is cut off, and the tooltip shows all of it
    this.add(new qx.ui.basic.Label(tag).set({ alignY: "middle" }), { flex: 1 });
    if (editable) {
      this.set({ paddingRight: 2 });
      this.add(this.getQxObject("remove"));
      this.getQxObject("remove").setToolTipText(this.tr("Delete tag “%1”", tag));
    }
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  remove() {
    return new qx.ui.form.Button(null, "@BootstrapIcons/x/14").set({ appearance: "flat-button", padding: 1, alignY: "middle" });
  }
}
