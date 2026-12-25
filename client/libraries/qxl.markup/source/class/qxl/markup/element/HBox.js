/**
 * The element `hbox`: widgets beside each other.
 */
qx.Class.define("qxl.markup.element.HBox", {
  extend: qx.ui.container.Composite,

  construct() {
    super(new qx.ui.layout.HBox(8));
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
