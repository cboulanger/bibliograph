/**
 * The element `window`: a modal window with widgets below each other.
 */
qx.Class.define("qxl.markup.element.Window", {
  extend: qx.ui.window.Window,

  construct() {
    super();
    this.set({
      layout: new qx.ui.layout.VBox(12),
      modal: true,
      showMinimize: false,
      showMaximize: false,
      allowMaximize: false,
      contentPadding: 12
    });
  }
});
