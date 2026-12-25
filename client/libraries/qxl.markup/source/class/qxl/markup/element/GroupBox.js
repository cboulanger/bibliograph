/**
 * The element `groupbox`: a frame with a heading and widgets below each other.
 */
qx.Class.define("qxl.markup.element.GroupBox", {
  extend: qx.ui.groupbox.GroupBox,

  construct() {
    super();
    this.setLayout(new qx.ui.layout.VBox(8));
  }
});
