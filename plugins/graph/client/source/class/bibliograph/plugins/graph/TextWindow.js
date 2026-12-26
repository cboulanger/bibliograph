/* global qxl */
/**
 * Lets users edit the relations of an item as text in the format Turtle. The widgets are in `TextWindow.xml`: `text`, `message`,
 * `cancel` and `save`. The result of `edit({ text })` is what the function `read` returns.
 *
 * @typedef {bibliograph.plugins.references.Statements.Statement} Statement
 */
@qx.decorator.Class()
class TextWindow extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.graph.markup.TextWindow;

  #read;
  #isReading = false;

  /**
   * @param {(text: string) => Promise<Statement[]>} read checks a text, and throws an error with a message for the user
   */
  constructor(read) {
    super();
    this.#read = read;
  }

  /**
   * Closes the window if the text is valid. Otherwise, the user can correct it
   *
   * @returns {Promise<void>}
   */
  async submit() {
    if (this.#isReading) {
      return;
    }
    this.#isReading = true;
    let statements;
    try {
      statements = await this.#read(this.getValues().text ?? "");
    } catch (error) {
      if (!this.isDisposed()) {
        this.getQxObject("message").set({ value: qx.bom.String.escape(error.message), visibility: "visible" });
      }
      return;
    } finally {
      this.#isReading = false;
    }
    if (!this.isDisposed()) {
      this.close(statements);
    }
  }
}
