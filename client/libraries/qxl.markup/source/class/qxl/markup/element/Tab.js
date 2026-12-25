/**
 * The element `tab`: a page of a `tabview`, with widgets below each other.
 */
qx.Class.define("qxl.markup.element.Tab", {
  extend: qx.ui.tabview.Page,

  construct() {
    super();
    this.setLayout(new qx.ui.layout.VBox(8));
  }
});
