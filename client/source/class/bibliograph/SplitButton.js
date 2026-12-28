/**
 * A button of the toolbar for a common action, with an arrow that opens a menu with alternatives. A click on the button does
 * what the first entry of the menu does, so the two cannot differ. Fill the menu with {@link bibliograph.Context#fillMenu}.
 *
 * Object IDs: `button` and `arrow`, beside the entries of the menu, which the button owns.
 */
@qx.decorator.Class()
class SplitButton extends qx.ui.toolbar.SplitButton {
  /** @type {qx.ui.command.Command|null} what a click does, if not the same as the first entry */
  #command = null;

  /** @type {qx.ui.menu.AbstractButton[]} */
  #entries = [];

  #onChange = () => this.#update();

  /**
   * @param {string} label
   * @param {string} icon
   */
  constructor(label, icon) {
    super(label, icon, new qx.ui.menu.Menu());
    ["button", "arrow"].forEach(id => this.addOwnedQxObject(this.getChildControl(id), id));
    this.addListener("execute", () => this.#getMain()?.execute());
    this.#update();
  }

  /**
   * Lets a click do something else than the first entry, for example if that needs a selection and the button does not
   *
   * @param {qx.ui.command.Command} command its label is shown in the tooltip
   */
  setMainCommand(command) {
    this.#command = command;
    ["changeEnabled", "changeLabel"].forEach(type => command.addListener(type, this.#onChange));
    this.#update();
  }

  /**
   * Is called by the menu whenever its visible entries change
   *
   * @param {qx.ui.menu.AbstractButton[]} entries in the order of display
   */
  setEntries(entries) {
    const types = ["changeEnabled", "changeLabel"];
    this.#entries.filter(entry => !entry.isDisposed()).forEach(entry => types.forEach(type => entry.removeListener(type, this.#onChange)));
    this.#entries = entries;
    entries.forEach(entry => types.forEach(type => entry.addListener(type, this.#onChange)));
    this.#update();
  }

  /** @returns {qx.ui.command.Command|qx.ui.menu.AbstractButton|null} */
  #getMain() {
    return this.#command ?? this.#entries[0] ?? null;
  }

  /** Shows what is possible now */
  #update() {
    if (this.isDisposed()) {
      return;
    }
    const main = this.#getMain();
    const label = main?.getLabel();
    this.getChildControl("button").set({
      enabled: Boolean(main?.getEnabled()),
      toolTipText: label ? `${this.getLabel()}: ${label}` : this.getLabel()
    });
    this.getChildControl("arrow").setEnabled(this.#entries.some(entry => entry.getEnabled()));
  }
}
