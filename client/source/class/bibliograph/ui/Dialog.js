/**
 * A window with a message, an optional text field, and buttons.
 */
@qx.decorator.Class({ name: "bibliograph.ui.Dialog", events: { done: "qx.event.type.Data" } })
class Dialog extends qx.ui.window.Window {
  #input;

  /**
   * @param {object} options
   * @param {string} [options.caption]
   * @param {string} options.message plain text
   * @param {string} [options.helpUrl] address with more information
   * @param {boolean} [options.cancelable] whether there is a button to cancel
   * @param {"text"|"password"} [options.input] whether there is a field, and of which kind
   * @param {string} [options.value] initial text of the field
   * @param {Array<{id: string, label: string}>} [options.choices] buttons that replace "OK". The object ID of each is
   *   `choice-` and its ID, which is also the result
   */
  constructor({ caption = "", message, helpUrl = "", cancelable = false, input, value = "", choices = [] }) {
    super(caption);
    this.#input = input;
    this.set({
      modal: true,
      showMinimize: false,
      showMaximize: false,
      allowMaximize: false,
      showClose: cancelable,
      resizable: false,
      width: 400,
      contentPadding: 15,
      layout: new qx.ui.layout.VBox(15)
    });
    // Rich text wraps, but the message is plain text
    this.getQxObject("message").setValue(qx.bom.String.escape(String(message)).replaceAll("\n", "<br>"));
    this.add(this.getQxObject("message"));
    if (helpUrl) {
      this.add(this.#link(helpUrl));
    }
    if (input) {
      this.getQxObject("input").setValue(value);
      this.add(this.getQxObject("input"));
    }
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(10, "right"));
    if (cancelable) {
      buttons.add(this.getQxObject("cancel"));
    }
    choices.forEach(choice => buttons.add(this.#choice(choice)));
    if (!choices.length) {
      buttons.add(this.getQxObject("ok"));
    }
    this.add(buttons);

    this.addListenerOnce("appear", () => {
      if (input) {
        this.getQxObject("input").focus();
        this.getQxObject("input").selectAllText();
      } else {
        buttons.getChildren().at(-1).focus();
      }
    });
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Enter" && !choices.length) {
        this.getQxObject("ok").execute();
      } else if (event.getKeyIdentifier() === "Escape" && cancelable) {
        this.close();
      }
    });
    this.addListenerOnce("close", () => this.#finish(null));
  }

  /** @returns {qx.ui.basic.Label} the text */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true, selectable: true });
  }

  /** @returns {qx.ui.form.TextField} the field for the answer */
  @qx.decorator.Object()
  input() {
    return this.#input === "password" ? new qx.ui.form.PasswordField() : new qx.ui.form.TextField();
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  ok() {
    const button = new qx.ui.form.Button(this.tr("OK")).set({ appearance: "primary-button" });
    button.addListener("execute", () => this.#finish(this.#input ? this.getQxObject("input").getValue() ?? "" : true));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  cancel() {
    const button = new qx.ui.form.Button(this.tr("Cancel"));
    button.addListener("execute", () => this.close());
    return button;
  }

  /**
   * @param {{id: string, label: string}} choice
   * @returns {qx.ui.form.Button}
   */
  #choice({ id, label }) {
    const button = new qx.ui.form.Button(label);
    button.addListener("execute", () => this.#finish(id));
    this.addOwnedQxObject(button, `choice-${id}`);
    return button;
  }

  /**
   * @param {string|boolean|null} result
   */
  #finish(result) {
    this.fireDataEvent("done", result);
  }

  /**
   * @param {string} url
   * @returns {qx.ui.basic.Label}
   */
  #link(url) {
    const link = new qx.ui.basic.Label(this.tr("More information")).set({ cursor: "pointer", textColor: "link" });
    link.addListener("tap", () => window.open(url, "_blank", "noopener"));
    return link;
  }
}
