/* global qxl */
/**
 * Asks for the text of a note. The widgets are in `NoteDialog.xml`.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.sample.NoteDialog" })
class NoteDialog extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.sample.markup.NoteDialog;

  /**
   * @param {string} text
   */
  checkText(text) {
    if (!text.trim()) {
      throw new qx.core.ValidationError("Validation Error", this.tr("Please enter a text"));
    }
  }
}
