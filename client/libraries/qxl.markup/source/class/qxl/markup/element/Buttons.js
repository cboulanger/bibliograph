/**
 * The element `buttons`: a row of buttons, aligned to the right. A `spacer` with `layout.flex="1"` moves those before it to
 * the left.
 */
qx.Class.define("qxl.markup.element.Buttons", {
  extend: qxl.markup.element.HBox,

  construct() {
    super();
    this.getLayout().setAlignX("right");
  }
});
