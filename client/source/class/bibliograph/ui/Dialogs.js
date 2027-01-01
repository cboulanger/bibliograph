/**
 * Messages and questions. Only one is open at a time, with the object ID `application/dialog`; others wait.
 *
 * They open in the browser window in which the user is working, because the content of a window can be in one of its own.
 */
@qx.define.Class()
class Dialogs {
  /** @type {Promise<unknown>} */
  #last = Promise.resolve();

  #owner;

  /** How often {@link #dismissMessages} was called */
  #dismissed = 0;

  /** @type {bibliograph.ui.Dialog|null} the message that is open */
  #message = null;

  /** @type {Window} the browser window in which the user did something last */
  #window = window;

  /**
   * @param {qx.core.Object} owner object that owns the open dialog
   */
  constructor(owner) {
    this.#owner = owner;
    const notice = event => {
      this.#window = event.currentTarget.defaultView;
    };
    const types = ["pointerdown", "keydown"];
    qx.bom.WindowRegistry.observe(
      win => types.forEach(type => win.document.addEventListener(type, notice, true)),
      win => {
        types.forEach(type => win.document.removeEventListener(type, notice, true));
        this.#window = window;
      }
    );
  }

  /**
   * Shows a message.
   *
   * @param {string} message
   * @param {string} [caption]
   * @returns {Promise<void>} ends when the user has closed it
   */
  async alert(message, caption) {
    const dismissed = this.#dismissed;
    await this.#open({ message, caption }, { isWanted: () => dismissed === this.#dismissed });
  }

  /**
   * Closes a message, and does not show those that wait. Questions stay, because somebody waits for the answer
   */
  dismissMessages() {
    this.#dismissed++;
    this.#message?.close();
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
   * @param {{caption?: string, value?: string, password?: boolean, helpUrl?: string}} [options] `value` is the initial
   *   text, `password` hides what is entered, `helpUrl` is the address of a page with more information
   * @returns {Promise<string|null>} null if the user has canceled
   */
  prompt(message, { caption, value, password = false, helpUrl } = {}) {
    return this.#open({ message, caption, value, helpUrl, cancelable: true, input: password ? "password" : "text" });
  }

  /**
   * Lets the user choose between a few answers.
   *
   * @param {string} message
   * @param {Array<{id: string, label: string}>} choices one button for each, the last one has the focus
   * @param {string} [caption]
   * @returns {Promise<string>} ID of the answer. The user has to give one
   */
  choose(message, choices, caption) {
    return this.#open({ message, caption, choices });
  }

  /**
   * Puts a window into the browser window in which the user is working, and back into the main window when that is closed. Call
   * this before the window is opened, if users can also open it from a browser window of its own, and for a new window each time.
   *
   * @param {qx.ui.window.Window} dialog
   */
  place(dialog) {
    const main = dialog.getLayoutParent();
    const native = qx.ui.core.Widget.getWidgetByElement(this.#window.document.body.firstElementChild);
    if (this.#window !== window && native instanceof qx.ui.window.NativeWindow) {
      native.add(dialog);
      native.addListenerOnce("close", () => {
        if (!dialog.isDisposed()) {
          main.add(dialog);
          dialog.center();
        }
      });
    }
    dialog.center();
  }

  /**
   * @param {ConstructorParameters<typeof bibliograph.ui.Dialog>[0]} options
   * @param {{isWanted?: () => boolean}} [message] for a message: whether to show it when its turn comes
   * @returns {Promise<string|boolean|null>}
   */
  #open(options, { isWanted } = {}) {
    const result = this.#last.then(
      () =>
        new Promise(resolve => {
          if (isWanted?.() === false) {
            resolve(null);
            return;
          }
          const dialog = new bibliograph.ui.Dialog(options);
          this.#message = isWanted ? dialog : null;
          this.#owner.addOwnedQxObject(dialog, "dialog");
          dialog.addListenerOnce("done", event => {
            this.#message = null;
            this.#owner.removeOwnedQxObject(dialog);
            resolve(event.getData());
            dialog.close();
            dialog.destroy();
          });
          this.place(dialog);
          dialog.open();
        })
    );
    this.#last = result;
    return result;
  }
}
