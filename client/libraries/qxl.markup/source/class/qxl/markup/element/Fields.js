/**
 * The element `fields`: labels on the left, fields on the right. The label of a field is only visible when the field is.
 */
qx.Class.define("qxl.markup.element.Fields", {
  extend: qx.ui.container.Composite,

  construct() {
    super();
    const layout = new qx.ui.layout.Grid(10, 8);
    layout.setColumnFlex(1, 1);
    layout.setColumnAlign(0, "right", "middle");
    this.setLayout(layout);
  },

  properties: {
    /** Space between the rows */
    spacing: { check: "Integer", init: 8, apply: "_applySpacing" }
  },

  members: {
    /** Number of rows so far */
    __rows: 0,

    /**
     * Adds a row
     *
     * @param widget {qx.ui.core.LayoutItem} usually a field
     * @param label {String?} text beside the widget
     * @param flex {Integer?} how much of the free height the row gets
     */
    addRow(widget, label, flex) {
      const row = this.__rows++;
      if (label) {
        const text = new qx.ui.basic.Label(label);
        text.setBuddy(widget);
        widget.bind("visibility", text, "visibility");
        this.add(text, { row, column: 0 });
        // Beside a high field, the label belongs to the first line
        if (widget instanceof qx.ui.form.TextArea || widget instanceof qx.ui.form.List || flex) {
          text.set({ alignY: "top", marginTop: 4 });
        }
      }
      this.add(widget, { row, column: 1 });
      if (flex) {
        this.getLayout().setRowFlex(row, flex);
      }
    },

    /**
     * @param value {Integer} the new space
     */
    _applySpacing(value) {
      this.getLayout().setSpacingY(value);
    }
  }
});
