/**
 * An example with all kinds of fields. The widgets are in `UserDialog.xml`.
 */
qx.Class.define("markupdemo.UserDialog", {
  extend: qxl.markup.Dialog,

  statics: {
    markup: markupdemo.markup.UserDialog
  },

  construct() {
    super();
    this.showExpiry();
  },

  members: {
    /** Only guests have a date */
    showExpiry() {
      const isGuest = this.getValues().role === "guest";
      this.getQxObject("expires").setVisibility(isGuest ? "visible" : "excluded");
    },

    /**
     * @param value {String}
     */
    checkPassword(value) {
      if (value.length < 8) {
        throw new qx.core.ValidationError("Validation Error", this.tr("At least 8 characters"));
      }
    },

    /** Deletes the password */
    resetPassword() {
      this.setValues({ password: "" });
    }
  }
});
