/**
 * Messages and questions. Only one is open at a time, with the object ID `application/dialog`; others wait.
 */
@qx.decorator.Class({ name: "bibliograph.ui.Dialogs" })
class Dialogs {
  /** @type {Promise<unknown>} */
  #last = Promise.resolve();

  #owner;

  /**
   * @param {qx.core.Object} owner object that owns the open dialog
   */
  constructor(owner) {
    this.#owner = owner;
  }

  /**
   * Shows a message.
   *
   * @param {string} message
   * @param {string} [caption]
   * @returns {Promise<void>} ends when the user has closed it
   */
  async alert(message, caption) {
    await this.#open({ message, caption });
  }

  /**
   * Asks for a confirmation.
   *
   * @param {string} message
   * @param {string} [caption]
   * @returns {Promise<boolean>}
   */
  async confirm(message, caption) {
    return (await this.#open({ message, caption, cancelable: true })) === true;
  }

  /**
   * Asks for a text.
   *
   * @param {string} message
   * @param {{caption?: string, password?: boolean, helpUrl?: string}} [options] `password` hides what is entered,
   *   `helpUrl` is the address of a page with more information
   * @returns {Promise<string|null>} null if the user has canceled
   */
  prompt(message, { caption, password = false, helpUrl } = {}) {
    return this.#open({ message, caption, helpUrl, cancelable: true, input: password ? "password" : "text" });
  }

  /**
   * @param {ConstructorParameters<typeof bibliograph.ui.Dialog>[0]} options
   * @returns {Promise<string|boolean|null>}
   */
  #open(options) {
    const result = this.#last.then(
      () =>
        new Promise(resolve => {
          const dialog = new bibliograph.ui.Dialog(options);
          this.#owner.addOwnedQxObject(dialog, "dialog");
          dialog.addListenerOnce("done", event => {
            this.#owner.removeOwnedQxObject(dialog);
            resolve(event.getData());
            dialog.close();
            dialog.destroy();
          });
          dialog.center();
          dialog.open();
        })
    );
    this.#last = result;
    return result;
  }
}
