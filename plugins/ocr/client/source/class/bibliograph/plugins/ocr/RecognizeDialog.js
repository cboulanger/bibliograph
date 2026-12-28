/* global qxl */
/**
 * Asks how to recognize the text of a PDF. The widgets are in `RecognizeDialog.xml`. The values are `{languages, rebuild, keep_old}`.
 */
@qx.decorator.Class()
class RecognizeDialog extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.ocr.markup.RecognizeDialog;

  /**
   * @param {string[]} languages codes of the languages that the server can recognize
   * @param {string} [reason] why the text is needed
   */
  constructor(languages, reason = "") {
    super();
    const names = new window.Intl.DisplayNames([qx.locale.Manager.getInstance().getLanguage()], { type: "language" });
    const list = this.getQxObject("languages");
    languages
      .map(code => ({ code, name: names.of(code) }))
      .sort((one, other) => one.name.localeCompare(other.name))
      .forEach(({ code, name }) => list.add(new qx.ui.form.ListItem(name, null, code)));
    if (reason) {
      this.getQxObject("reason").set({ value: qx.bom.String.escape(reason), visibility: "visible" });
    }
    this.checkLanguages();
  }

  /** At least one language is needed */
  checkLanguages() {
    this.getQxObject("start").setEnabled(!this.getQxObject("languages").isSelectionEmpty());
  }
}
