/**
 * A form for the settings that a plugin describes on the server, for the whole installation or for one library. Fields that
 * depend on a choice appear with it.
 *
 * Object IDs: `setting-<id>` for each field, `remove-<id>` for a password or key that is stored, `reset-<id>` for another
 * setting that is stored, `save` and `check`, and `reset` with a footer. For lists, `setting-<id>` is a {@link bibliograph.plugins.access_admin.ListSetting}.
 * They store each change at once, so a form with nothing but lists has no button to save.
 *
 * @typedef {{id: string, kind: "text"|"long"|"number"|"boolean"|"choice"|"secret"|"list", labels: Record<string, string>,
 *   help: Record<string, string>, default: string|number|boolean, options: Array<{value: string, labels: Record<string, string>}>,
 *   only_if: Record<string, string[]>, entries?: bibliograph.plugins.access_admin.ListSetting.EntryList|null}} Field
 * @typedef {{fields: Field[], values: Record<string, unknown>, changed?: string[], stored?: string[], can_check: boolean}}
 *   Description `changed` has the IDs of the settings that are stored; the others have their default. Without it, the form is
 *   for something new, and all its values are changes. `stored` has the IDs of passwords and keys whose value the server has,
 *   but does not tell
 */
@qx.decorator.Class({
  events: {
    /** What the user has entered was stored */
    settled: "qx.event.type.Event"
  }
})
class SettingsForm extends bibliograph.plugins.access_admin.Details {
  /** @type {Description} */
  #settings;

  /** @type {(field: string) => bibliograph.plugins.access_admin.ListSetting.Handlers} */
  #listHandlers;

  /** @type {boolean} */
  #hasFooter;

  /** @type {Record<string, unknown>} what the fields contain, as text for numbers. Passwords only if the user has entered one */
  #entered;

  /** @type {Set<string>} passwords and keys that will be deleted */
  #removed = new Set();

  /** @type {Set<string>} other settings that will return to their default */
  #reset = new Set();

  /**
   * @param {Description} settings
   * @param {(field: string) => bibliograph.plugins.access_admin.ListSetting.Handlers} [listHandlers] what lists use to store
   *   something and to ask the plugin, by the ID of the setting. Only forms with lists need it
   * @param {{hasFooter?: boolean}} [options] with `hasFooter`, the owner places the object `buttons`, if {@link #hasButtons}.
   *   Otherwise the buttons are below the fields
   */
  constructor(settings, listHandlers, { hasFooter = false } = {}) {
    super();
    this.#hasFooter = hasFooter;
    this.#listHandlers = listHandlers;
    this.#settings = settings;
    this.#entered = { ...settings.values };
    this.#build();
  }

  /** @returns {qx.ui.form.Button} the owner of the form adds what it does */
  @qx.decorator.Object("save")
  saveButton() {
    return new qx.ui.form.Button(this.tr("Save"));
  }

  /** @returns {qx.ui.form.Button} the owner of the form adds what it does */
  @qx.decorator.Object("check")
  checkButton() {
    return new qx.ui.form.Button(this.tr("Save and check"));
  }

  /** @returns {qx.ui.form.Button} returns all settings to their default, except passwords, keys and lists */
  @qx.decorator.Object("reset")
  resetButton() {
    const button = new qx.ui.form.Button(this.tr("Reset all")).set({
      toolTipText: this.tr("Return all settings to their defaults, except passwords, keys and lists. It applies when you save.")
    });
    button.addListener("execute", () => {
      this.#resettable().forEach(({ id, default: init }) => {
        this.#reset.add(id);
        this.#entered[id] = init;
      });
      this.#rebuild();
    });
    return button;
  }

  /** @returns {qx.ui.container.Composite} the buttons for the whole form */
  @qx.decorator.Object()
  buttons() {
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    ["save", ...(this.#settings.can_check ? ["check"] : [])].forEach(id => row.add(this.getQxObject(id)));
    if (this.#hasFooter) {
      row.add(new qx.ui.core.Spacer(), { flex: 1 });
      row.add(this.getQxObject("reset"));
    }
    return row;
  }

  /**
   * @returns {boolean} false if there is nothing to save, because lists store their changes at once
   */
  hasButtons() {
    return this.#settings.can_check || this.#settings.fields.some(({ kind }) => kind !== "list");
  }

  /**
   * What to store. Settings are missing if they stay as they are, and null if they return to their default. For passwords
   * and keys, null deletes them.
   *
   * @returns {Record<string, unknown>}
   */
  getChanges() {
    const changes = {};
    for (const { id, kind } of this.#settings.fields.filter(field => field.kind !== "list")) {
      const value = this.#entered[id];
      if (kind === "secret") {
        if (value) {
          changes[id] = value;
        } else if (this.#removed.has(id)) {
          changes[id] = null;
        }
      } else if (this.#reset.has(id)) {
        changes[id] = null;
      } else {
        const text = String(value ?? "").trim();
        // The server refuses a text that is no number, with the name of the field
        const entered = kind === "number" && text && !Number.isNaN(Number(text)) ? Number(text) : value ?? "";
        if (!this.#settings.changed || entered !== this.#settings.values[id]) {
          changes[id] = entered;
        }
      }
    }
    return changes;
  }

  /**
   * Call it when the changes are stored. Passwords and keys disappear from the form, and other fields can be reset.
   *
   * @param {Record<string, unknown>} changes what was stored
   */
  settle(changes) {
    const values = { ...this.#settings.values };
    const changed = new Set(this.#settings.changed);
    for (const { id, kind, default: init } of this.#settings.fields) {
      if (kind !== "secret" && id in changes) {
        values[id] = changes[id] ?? init;
        changed[changes[id] === null ? "delete" : "add"](id);
      }
    }
    this.#settings = { ...this.#settings, values, changed: [...changed] };
    this.#reset.clear();
    this.#settings.fields.filter(({ kind }) => kind === "secret").forEach(({ id }) => {
      if (this.#entered[id]) {
        this.#settings = { ...this.#settings, stored: [...(this.#settings.stored ?? []), id] };
        this.#entered[id] = "";
      } else if (this.#removed.has(id)) {
        this.#settings = { ...this.#settings, stored: this.#settings.stored.filter(each => each !== id) };
      }
    });
    this.#removed.clear();
    this.#rebuild();
    this.fireEvent("settled");
  }

  /** @returns {Description} what is stored, as far as the form knows */
  getSettings() {
    return this.#settings;
  }

  /** Creates the fields that fit the present choices */
  #build() {
    const hasOwnButtons = !this.#hasFooter && this.hasButtons();
    if (hasOwnButtons) {
      const buttons = this.getQxObject("buttons");
      buttons.getLayoutParent()?.remove(buttons); // Otherwise they would be destroyed with the fields
    }
    this.clear();
    for (const field of this.#settings.fields) {
      const { id, kind, labels, help, only_if: conditions } = field;
      if (kind === "list") {
        const { ListSetting } = bibliograph.plugins.access_admin;
        this.addWide(`setting-${id}`, new ListSetting(field, this.#settings.values[id], this.#listHandlers(id)));
        continue;
      }
      if (Object.entries(conditions).every(([other, values]) => values.includes(this.#entered[other]))) {
        this.#addSetting(field, bibliograph.api.localize(labels));
        this.addText(bibliograph.api.localize(help), 1);
      }
    }
    if (hasOwnButtons) {
      this.addRow([{ widget: this.getQxObject("buttons") }]);
    }
    this.#updateReset();
  }

  /**
   * @returns {Field[]} the settings that "Reset all" changes
   */
  #resettable() {
    return this.#settings.fields.filter(({ kind }) => kind !== "secret" && kind !== "list");
  }

  /** "Reset all" can be used if something differs from the defaults */
  #updateReset() {
    if (this.#hasFooter && this.hasButtons()) {
      const differs = ({ id, default: init }) =>
        String(this.#entered[id] ?? "") !== String(init ?? "") || (this.#settings.changed?.includes(id) && !this.#reset.has(id));
      this.getQxObject("reset").setEnabled(this.#resettable().some(differs));
    }
  }

  /**
   * @param {Field} field
   * @param {string} label
   */
  #addSetting(field, label) {
    const { id, kind } = field;
    const name = `setting-${id}`;
    if (kind === "secret") {
      const isStored = this.#settings.stored?.includes(id) && !this.#removed.has(id);
      const widget = new qx.ui.form.PasswordField(this.#entered[id] ?? "").set({
        width: 250,
        placeholder: isStored ? this.tr("Stored") : this.tr("Not stored")
      });
      // Otherwise, browsers offer the password of the user
      widget.getContentElement().setAttribute("autocomplete", "new-password");
      this.#watch(widget, id);
      const remove = new qx.ui.form.Button(this.tr("Remove"));
      remove.addListener("execute", () => {
        this.#removed.add(id);
        this.#entered[id] = "";
        this.#rebuild();
      });
      this.addRow([{ id: name, widget }, ...(isStored ? [{ id: `remove-${id}`, widget: remove }] : [])], label);
      return;
    }
    let widget;
    if (kind === "choice") {
      const box = new qx.ui.form.SelectBox();
      field.options.forEach(({ value, labels }) => box.add(new qx.ui.form.ListItem(bibliograph.api.localize(labels), null, value)));
      box.setModelSelection([this.#entered[id]]);
      box.addListener("changeSelection", event => {
        this.#entered[id] = event.getData()[0].getModel();
        this.#reset.delete(id);
        this.#updateReset();
        if (this.#settings.fields.some(({ only_if: conditions }) => id in conditions)) {
          this.#rebuild();
        }
      });
      widget = box;
    } else {
      widget =
        kind === "boolean" ? new qx.ui.form.CheckBox() :
          kind === "long" ? new qx.ui.form.TextArea().set({ minimalLineHeight: 5, wrap: false }) :
            new qx.ui.form.TextField();
      const value = this.#entered[id];
      widget.setValue(kind === "boolean" ? value : String(value ?? ""));
      this.#watch(widget, id);
    }
    if (!this.#settings.changed?.includes(id) || this.#reset.has(id)) {
      this.addField(name, label, widget);
      return;
    }
    const reset = new qx.ui.form.Button(this.tr("Reset")).set({
      allowGrowY: false,
      toolTipText: this.tr("Return to the default. It applies when you save.")
    });
    reset.addListener("execute", () => {
      this.#reset.add(id);
      this.#entered[id] = field.default;
      this.#rebuild();
    });
    this.addRow([{ id: name, widget, flex: kind === "text" || kind === "long" || kind === "number" ? 1 : 0 }, { id: `reset-${id}`, widget: reset }], label);
  }

  /**
   * Remembers what the user enters
   *
   * @param {qx.ui.form.TextField|qx.ui.form.TextArea|qx.ui.form.CheckBox} widget
   * @param {string} id
   */
  #watch(widget, id) {
    if (widget instanceof qx.ui.form.AbstractField) {
      widget.setLiveUpdate(true); // The fields can be created again while the user is typing
    }
    widget.addListener("changeValue", event => {
      this.#entered[id] = event.getData();
      this.#reset.delete(id);
      this.#updateReset();
    });
  }

  /** Creates the fields again, after the event that has caused it, because its widget is destroyed */
  #rebuild() {
    const build = () => {
      if (!this.isDisposed()) {
        this.#build();
        // Until the new fields are in the page, the user would type into the old ones
        qx.ui.core.queue.Manager.flush();
      }
    };
    qx.event.Timer.once(build, this, 0);
  }
}
