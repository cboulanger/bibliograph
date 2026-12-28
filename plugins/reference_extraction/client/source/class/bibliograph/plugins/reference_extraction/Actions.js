/**
 * What the user can do with the ticked references, below the list "Citing".
 *
 * Object IDs: `submit`, `search`, `message` and `cancel`.
 */
@qx.decorator.Class({
  events: {
    /** Look up all references in databases */
    search: "qx.event.type.Event",
    cancel: "qx.event.type.Event"
  },
  include: [qx.locale.MTranslation]
})
class Actions extends qx.ui.container.Composite {
  #command;

  /** What has happened last */
  #text = "";

  /** @type {{done: number, total: number}|null} */
  #running = null;

  /**
   * @param {qx.ui.command.Command} add
   */
  constructor(add) {
    super(new qx.ui.layout.HBox(12).set({ alignY: "middle" }));
    this.setPadding(8, 10);
    this.#command = add;
    this.getQxObject("submit").setCommand(add);
    this.add(this.getQxObject("submit"));
    this.add(this.getQxObject("search"));
    this.add(this.getQxObject("message"), { flex: 1 });
    this.add(this.getQxObject("cancel"));
    this.showMessage("");
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  submit() {
    return new qx.ui.form.Button();
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  search() {
    const button = new qx.ui.form.Button(this.tr("Find records")).set({ visibility: "excluded" });
    button.addListener("execute", () => this.fireEvent("search"));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  cancel() {
    const button = new qx.ui.form.Button(this.tr("Cancel")).set({ visibility: "excluded" });
    button.addListener("execute", () => this.fireEvent("cancel"));
    return button;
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
    this.#text = text;
    this.#refresh();
  }

  /**
   * @param {string[]} databases the names of those that can be asked. Without any, there is no button
   */
  showDatabases(databases) {
    const button = this.getQxObject("search");
    button.setVisibility(databases.length ? "visible" : "excluded");
    button.setToolTipText(
      this.tr("Sends title, author, year and identifiers of the references that are not in the library to: %1", databases.join(", "))
    );
  }

  /**
   * @param {{done: number, total: number}|null} running the search that is under way
   */
  showSearching(running) {
    this.#running = running;
    this.getQxObject("search").setEnabled(!running);
    this.getQxObject("cancel").setVisibility(running ? "visible" : "excluded");
    this.#refresh();
  }

  #refresh() {
    const { done = 0, total = 0 } = this.#running ?? {};
    const hint = this.tr("References that are not in the library are kept. You can add them at any time.");
    const progress = total ? this.tr("Finding records: %1 of %2", done, total) : this.tr("Finding records …");
    this.getQxObject("message").setValue(qx.bom.String.escape(String(this.#running ? progress : this.#text || hint)));
  }
}
