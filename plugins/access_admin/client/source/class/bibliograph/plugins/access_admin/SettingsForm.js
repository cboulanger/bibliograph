/**
 * A form for the settings that a plugin describes on the server, for the whole installation or for one library. Fields that
 * depend on a choice appear with it.
 *
 * Object IDs: `setting-<id>` for each field, `remove-<id>` for a password or key that is stored, `save` and `check`.
 *
 * @typedef {{id: string, kind: "text"|"long"|"number"|"boolean"|"choice"|"secret", labels: Record<string, string>,
 *   help: Record<string, string>, options: Array<{value: string, labels: Record<string, string>}>,
 *   only_if: Record<string, string[]>}} Field
 * @typedef {{fields: Field[], values: Record<string, unknown>, stored?: string[], can_check: boolean}} Description `stored` has
 *   the IDs of passwords and keys whose value the server has, but does not tell
 */
@qx.decorator.Class({ name: "bibliograph.plugins.access_admin.SettingsForm" })
class SettingsForm extends bibliograph.plugins.access_admin.Details {
  /** @type {Description} */
  #settings;

  /** @type {Record<string, unknown>} what the fields contain, as text for numbers. Passwords only if the user has entered one */
  #entered;

  /** @type {Set<string>} passwords and keys that will be deleted */
  #removed = new Set();

  /**
   * @param {Description} settings
   */
  constructor(settings) {
    super();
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

  /**
   * What to store. Passwords and keys are missing if they stay as they are, and null if they are to be deleted.
   *
   * @returns {Record<string, unknown>}
   */
  getChanges() {
    const changes = {};
    for (const { id, kind } of this.#settings.fields) {
      const value = this.#entered[id];
      if (kind === "secret") {
        if (value) {
          changes[id] = value;
        } else if (this.#removed.has(id)) {
          changes[id] = null;
        }
      } else {
        // Something that is no number becomes null, which the server refuses with the name of the field
        changes[id] = kind === "number" ? Number(String(value ?? "").trim() || NaN) : value ?? "";
      }
    }
    return changes;
  }

  /** Call it when the changes are stored, so that passwords and keys disappear from the form */
  settle() {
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
  }

  /** Creates the fields that fit the present choices */
  #build() {
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    ["save", ...(this.#settings.can_check ? ["check"] : [])].forEach(id => buttons.add(this.getQxObject(id)));
    this.clear();
    for (const field of this.#settings.fields) {
      const { labels, help, only_if: conditions } = field;
      if (Object.entries(conditions).every(([other, values]) => values.includes(this.#entered[other]))) {
        this.#addSetting(field, SettingsForm.#translate(labels));
        this.addText(SettingsForm.#translate(help), 1);
      }
    }
    this.addRow([{ widget: buttons }]);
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
    } else if (kind === "choice") {
      const box = new qx.ui.form.SelectBox();
      field.options.forEach(({ value, labels }) => box.add(new qx.ui.form.ListItem(SettingsForm.#translate(labels), null, value)));
      box.setModelSelection([this.#entered[id]]);
      box.addListener("changeSelection", event => {
        this.#entered[id] = event.getData()[0].getModel();
        if (this.#settings.fields.some(({ only_if: conditions }) => id in conditions)) {
          this.#rebuild();
        }
      });
      this.addField(name, label, box);
    } else {
      const widget =
        kind === "boolean" ? new qx.ui.form.CheckBox() :
          kind === "long" ? new qx.ui.form.TextArea().set({ minimalLineHeight: 5, wrap: false }) :
            new qx.ui.form.TextField();
      const value = this.#entered[id];
      widget.setValue(kind === "boolean" ? value : String(value ?? ""));
      this.#watch(widget, id);
      this.addField(name, label, widget);
    }
  }

  /**
   * Remembers what the user enters
   *
   * @param {qx.ui.form.TextField|qx.ui.form.TextArea|qx.ui.form.CheckBox} widget
   * @param {string} id
   */
  #watch(widget, id) {
    widget.addListener("changeValue", event => {
      this.#entered[id] = event.getData();
    });
  }

  /** Creates the fields again, after the event that has caused it, because its widget is destroyed */
  #rebuild() {
    qx.event.Timer.once(() => this.isDisposed() || this.#build(), this, 0);
  }

  /**
   * @param {Record<string, string>} texts by language
   * @returns {string} an empty string if there is none
   */
  static #translate(texts) {
    return texts[qx.locale.Manager.getInstance().getLanguage()] ?? texts.en ?? "";
  }
}
