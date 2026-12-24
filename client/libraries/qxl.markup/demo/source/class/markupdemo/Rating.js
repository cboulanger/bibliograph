/**
 * An own widget, in markup `demo:rating`, see `markup.json`.
 */
qx.Class.define("markupdemo.Rating", {
  extend: qx.ui.form.Spinner,

  construct() {
    super(1, 3, 5);
  }
});
