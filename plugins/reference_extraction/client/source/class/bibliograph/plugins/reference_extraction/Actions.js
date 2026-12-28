/**
 * What the user can do with the ticked references, below the list "Citing".
 *
 * Object IDs: `submit` and `message`.
 */
@qx.decorator.Class({ include: [qx.locale.MTranslation] })
class Actions extends qx.ui.container.Composite {
  #command;

  /**
   * @param {qx.ui.command.Command} add
   */
  constructor(add) {
    super(new qx.ui.layout.HBox(12).set({ alignY: "middle" }));
    this.setPadding(8, 10);
    this.#command = add;
    this.getQxObject("submit").setCommand(add);
    this.add(this.getQxObject("submit"));
    this.add(this.getQxObject("message"), { flex: 1 });
    this.showMessage("");
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  submit() {
    return new qx.ui.form.Button();
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, textColor: "text-muted" });
  }

  /**
   * @param {number} number how many references are ticked
   */
  showNumber(number) {
    this.#command.setLabel(this.tr("Add the selected (%1)", number));
  }

  /**
   * @param {string} text what has happened. Empty: the usual hint
   */
  showMessage(text) {
    const hint = this.tr("References that are not in the library are kept. You can add them at any time.");
    this.getQxObject("message").setValue(qx.bom.String.escape(String(text || hint)));
  }
}
