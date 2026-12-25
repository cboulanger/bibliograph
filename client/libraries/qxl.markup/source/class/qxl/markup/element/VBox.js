/**
 * The element `vbox`: widgets below each other.
 */
qx.Class.define("qxl.markup.element.VBox", {
  extend: qx.ui.container.Composite,

  construct() {
    super(new qx.ui.layout.VBox(8));
  },

  properties: {
    /** Space between the widgets */
    spacing: { check: "Integer", init: 8, apply: "_applySpacing" }
  },

  members: {
    /**
     * @param value {Integer} the new space
     */
    _applySpacing(value) {
      this.getLayout().setSpacing(value);
    }
  }
});
