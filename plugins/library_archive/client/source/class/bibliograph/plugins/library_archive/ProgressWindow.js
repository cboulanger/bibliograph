/* global qxl */
/**
 * Shows how far an export or import is. The widgets are in `ProgressWindow.xml`: `status` and `close`.
 */
@qx.define.Class()
class ProgressWindow extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.library_archive.markup.ProgressWindow;

  /**
   * @param {string} caption
   */
  constructor(caption) {
    super();
    this.getQxObject("window").setCaption(caption);
  }

  /**
   * Shows what happens now. Does nothing if the user has closed the window
   *
   * @param {string} text
   * @param {number|null} [percent]
   */
  showStatus(text, percent = null) {
    if (!this.isDisposed()) {
      this.getQxObject("status").setValue(bibliograph.api.toHtml(percent === null ? text : `${text} ${Math.round(percent)} %`));
    }
  }

  /** Closes the window, if the user has not done so */
  finish() {
    if (!this.isDisposed()) {
      this.close(null);
    }
  }
}
