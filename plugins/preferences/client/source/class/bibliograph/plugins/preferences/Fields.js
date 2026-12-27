/**
 * Fields for the settings that plugins contribute, each with a button to return to the default. Object IDs: the ID of each
 * setting, and `reset-<ID>` for the button beside it.
 *
 * @typedef {{id: string, label: string, kind: "boolean"|"choice"|"text", init: unknown,
 *   choices?: Array<{id: string, label: string}>}} Setting
 */
@qx.decorator.Class()
class Fields extends qx.ui.container.Composite {
  #change;

  /** @type {qx.core.Object} */
  #owner;

  /** @type {Map<string, {setting: Setting, widget: qx.ui.core.Widget, reset: qx.ui.form.Button}>} by the IDs of the settings */
  #fields = new Map();

  /** Whether the program is filling in the fields */
  #filling = false;

  /**
   * @param {(values: Record<string, unknown>) => Promise<void>} change stores a value, or null for the default. It shows
   *   errors itself
   * @param {qx.core.Object} [owner] owner of the fields for their object IDs, by default this container
   */
  constructor(change, owner) {
    super(new qx.ui.layout.Grid(10, 8));
    this.#change = change;
    this.#owner = owner ?? this;
  }

  /**
   * Replaces all fields. Call `showValues` afterwards.
   *
   * @param {Setting[]} settings
   */
  showSettings(settings) {
    this.#fields.forEach(({ widget, reset }) => [widget, reset].forEach(each => this.#owner.removeOwnedQxObject(each)));
    this.#fields.clear();
    this.removeAll().forEach(widget => widget.destroy());
    settings.forEach((setting, row) => {
      const widget = this.#createField(setting);
      const reset = new qx.ui.form.Button(this.tr("Reset")).set({ toolTipText: this.tr("Return to the default") });
      reset.addListener("execute", () => this.#change({ [setting.id]: null }));
      this.add(new qx.ui.basic.Label(setting.label).set({ alignY: "middle" }), { row, column: 0 });
      this.add(widget, { row, column: 1 });
      this.add(reset, { row, column: 2 });
      this.#owner.addOwnedQxObject(widget, setting.id);
      this.#owner.addOwnedQxObject(reset, `reset-${setting.id}`);
      this.#fields.set(setting.id, { setting, widget, reset });
    });
  }

  /**
   * @param {Record<string, unknown>} stored values that can be reset, by the IDs of the settings
   * @param {Record<string, unknown>} [defaults] used instead of the defaults in the code
   */
  showValues(stored, defaults = {}) {
    this.#filling = true;
    this.#fields.forEach(({ setting, widget, reset }, id) => {
      const value = stored[id] ?? defaults[id] ?? setting.init;
      reset.setVisibility(id in stored ? "visible" : "hidden");
      if (setting.kind === "choice") {
        widget.setModelSelection([value]);
      } else {
        widget.setValue(value);
      }
    });
    this.#filling = false;
  }

  /**
   * @param {Setting} setting
   * @returns {qx.ui.core.Widget}
   */
  #createField({ id, kind, choices }) {
    const change = value => this.#filling || this.#change({ [id]: value });
    if (kind === "choice") {
      const box = new qx.ui.form.SelectBox().set({ width: 200 });
      choices.forEach(choice => box.add(new qx.ui.form.ListItem(choice.label, null, choice.id)));
      box.addListener("changeSelection", event => change(event.getData()[0]?.getModel()));
      return box;
    }
    const field = kind === "boolean" ? new qx.ui.form.CheckBox() : new qx.ui.form.TextField().set({ width: 200 });
    field.addListener("changeValue", event => change(event.getData()));
    return field;
  }
}
