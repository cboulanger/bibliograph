/**
 * A window in which users tick what they want to take over from other services.
 *
 * Object IDs: `message`, `save`, `cancel`, and the check boxes that subclasses add with {@link #addChoice}.
 */
@qx.decorator.Class()
class ChoiceWindow extends bibliograph.Window {
  /** @type {PromiseWithResolvers<unknown[]|null>} */
  #answer = Promise.withResolvers();

  /** @type {Array<{box: qx.ui.form.CheckBox, value: unknown}>} */
  #choices = [];

  /**
   * @param {string} caption
   * @param {string} save label of the button that ends the choice
   * @param {qx.ui.container.Composite} list where subclasses show what can be chosen
   */
  constructor(caption, save, list) {
    super(caption);
    this.set({ layout: new qx.ui.layout.VBox(10), modal: true, showMinimize: false, width: 760, height: 520, contentPadding: 12 });
    this.add(this.getQxObject("message"));
    this.add(new qx.ui.container.Scroll(list), { flex: 1 });
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5, "right"));
    buttons.add(this.getQxObject("cancel"));
    buttons.add(this.getQxObject("save"));
    this.add(buttons);
    this.getQxObject("save").setLabel(save);
    this.addListener("appear", () => this.center());
    this.addListener("close", () => this.#answer.resolve(null));
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Escape") {
        this.close();
      }
    });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  cancel() {
    const button = new qx.ui.form.Button(this.tr("Cancel"));
    button.addListener("execute", () => this.close());
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  save() {
    const button = new qx.ui.form.Button().set({ enabled: false });
    button.addListener("execute", () => {
      this.#answer.resolve(this.#choices.filter(({ box }) => box.getValue()).map(({ value }) => value));
      this.close();
    });
    return button;
  }

  /**
   * Opens the window.
   *
   * @returns {Promise<unknown[]|null>} the values that were ticked, in their order, or null if the user closes the window
   */
  ask() {
    this.open();
    return this.#answer.promise;
  }

  /**
   * @param {string[]} texts plain texts, one for each line
   * @param {boolean} [isError]
   */
  showMessage(texts, isError = false) {
    this.getQxObject("message").set({
      value: texts.filter(Boolean).map(text => qx.bom.String.escape(String(text))).join("<br>"),
      textColor: isError ? "invalid" : null
    });
  }

  /**
   * Creates a check box for something that can be chosen.
   *
   * @param {string} id
   * @param {unknown} value what {@link #ask} returns
   * @param {boolean} isTicked
   * @returns {qx.ui.form.CheckBox}
   */
  addChoice(id, value, isTicked) {
    const box = new qx.ui.form.CheckBox().set({ value: isTicked, alignY: "top" });
    this.addOwnedQxObject(box, id);
    this.#choices.push({ box, value });
    const update = () => this.getQxObject("save").setEnabled(this.#choices.some(choice => choice.box.getValue()));
    box.addListener("changeValue", update);
    update();
    return box;
  }
}
