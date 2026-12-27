/**
 * The dialog for an entry of a list. If the plugin can look something up, a new entry begins with the address alone; the
 * other fields appear with what the plugin has found out. A trial shows whether the entry works before it is stored.
 *
 * Object IDs: `field-<id>` for each field, see {@link bibliograph.plugins.access_admin.ChoiceField}, `look-up`, `message` with
 * the result of the look-up, `trial`, `try`, `result`, `problem`, `cancel` and `save`.
 *
 * @typedef {{message: Record<string, string>, is_complete: boolean, is_usable: boolean, values: Record<string, string>,
 *   options: Record<string, bibliograph.plugins.access_admin.ChoiceField.Option[]>}} LookUp
 * @typedef {{total: number, results: Array<{title: string, note: string}>, placeholders: Record<string, Record<string, string>>,
 *   problem: Record<string, string>, field: string}} Trial
 */
@qx.decorator.Class()
class EntryDialog extends qx.ui.window.Window {
  static LABEL_WIDTH = 170;

  /** @type {bibliograph.plugins.access_admin.ListSetting.EntryList} */
  #description;

  /** @type {Record<string, string>|null} */
  #stored;

  #handlers;

  #form = new qx.ui.container.Composite(new qx.ui.layout.Grid(10, 8)).set({ paddingRight: 6 });

  #scroll = new qx.ui.container.Scroll();

  #row = 0;

  /** @type {Map<string, {input: bibliograph.plugins.access_admin.ChoiceField, label: qx.ui.basic.Label}>} */
  #fields = new Map();

  /** @type {qx.ui.core.Widget[]} what is hidden before the look-up */
  #rest = [];

  /** @type {Record<string, Record<string, string>>} texts to replace, by field */
  #placeholders = {};

  /**
   * @param {bibliograph.plugins.access_admin.ListSetting.EntryList} description
   * @param {Record<string, string>|null} values null for a new entry
   * @param {object} handlers
   * @param {(values: Record<string, string>) => Promise<void>} handlers.save an error keeps the dialog open
   * @param {(values: Record<string, string>) => Promise<LookUp>} handlers.lookUp
   * @param {(values: Record<string, string>, text: string) => Promise<Trial>} handlers.tryOut
   */
  constructor(description, values, handlers) {
    super(bibliograph.api.localize(values ? description.edit : description.add));
    this.#description = description;
    this.#stored = values;
    this.#handlers = handlers;
    this.set({
      modal: true,
      showMinimize: false,
      showMaximize: false,
      allowMaximize: false,
      resizable: false,
      width: 640,
      contentPadding: 15,
      layout: new qx.ui.layout.VBox(12)
    });
    const layout = this.#form.getLayout();
    layout.setColumnFlex(1, 1);
    layout.setColumnWidth(0, this.constructor.LABEL_WIDTH);
    this.#build();

    this.#scroll.add(this.#form);
    // As high as the content, if the browser window has room for it
    this.#form.addListener("resize", () => {
      const available = this.getApplicationRoot().getBounds().height - 150;
      this.#scroll.setHeight(Math.min(this.#form.getBounds().height, available));
    });
    this.add(this.#scroll);
    this.add(this.getQxObject("problem"));
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(10, "right"));
    buttons.add(this.getQxObject("cancel"));
    buttons.add(this.getQxObject("save"));
    this.add(buttons);

    this.addListener("resize", () => this.center());
    this.addListenerOnce("appear", () => this.#fields.values().next().value.input.getQxObject("text").focus());
    this.addListener("keypress", event => event.getKeyIdentifier() === "Escape" && this.close());
    this.#showRest(Boolean(values) || !description.can_look_up);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("look-up")
  lookUpButton() {
    const button = new qx.ui.form.Button(this.tr("Look up"));
    button.addListener("execute", () => this.#lookUp());
    return button;
  }

  /** @returns {qx.ui.basic.Atom} */
  @qx.decorator.Object()
  message() {
    const message = new qx.ui.basic.Atom().set({ rich: true, gap: 8, padding: 10, decorator: "box", visibility: "excluded" });
    message.getContentElement().setAttribute("role", "status");
    message.getChildControl("label").set({ wrap: true, selectable: true });
    return message;
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  trial() {
    const field = new qx.ui.form.TextField().set({ placeholder: this.tr("Words, as users enter them") });
    field.addListener("keypress", event => event.getKeyIdentifier() === "Enter" && this.#tryOut());
    return field;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("try")
  tryButton() {
    const button = new qx.ui.form.Button(this.tr("Try"));
    button.addListener("execute", () => this.#tryOut());
    return button;
  }

  /** @returns {qx.ui.basic.Label} what a trial has found, or why it has failed */
  @qx.decorator.Object()
  result() {
    const label = new qx.ui.basic.Label().set({
      rich: true,
      wrap: true,
      selectable: true,
      allowGrowX: true,
      padding: 10,
      decorator: "box",
      visibility: "excluded"
    });
    label.getContentElement().setAttribute("role", "status");
    return label;
  }

  /** @returns {qx.ui.basic.Label} why the entry cannot be stored */
  @qx.decorator.Object()
  problem() {
    const label = new qx.ui.basic.Label().set({ rich: true, wrap: true, selectable: true, textColor: "invalid", visibility: "excluded" });
    label.getContentElement().setAttribute("role", "alert");
    return label;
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
    const button = new qx.ui.form.Button(this.#stored ? this.tr("Save") : this.tr("Add")).set({ appearance: "primary-button" });
    button.addListener("execute", () => this.#save());
    return button;
  }

  // Fields

  /** Creates the fields */
  #build() {
    const { localize } = bibliograph.api;
    const { fields, address, can_look_up: canLookUp, trial } = this.#description;
    // The address comes first, because the look-up begins with it
    const ordered = canLookUp ? [...fields].sort((a, b) => (b.id === address) - (a.id === address)) : fields;
    for (const { id, labels, help, example } of ordered) {
      const isStart = canLookUp && id === address;
      const input = new bibliograph.plugins.access_admin.ChoiceField(localize(example));
      this.addOwnedQxObject(input, `field-${id}`);
      input.setValue(this.#stored?.[id] ?? "");
      input.addListener("changeValue", () => this.#onChange(id));
      const label = this.#addRow(localize(labels), isStart ? [input, this.getQxObject("look-up")] : [input], !isStart);
      input.getQxObject("text").getContentElement().setAttribute("aria-label", localize(labels));
      this.#fields.set(id, { input, label });
      this.#addText(localize(help), !isStart);
      if (isStart) {
        input.addListener("keypress", event => event.getKeyIdentifier() === "Enter" && this.#lookUp());
        this.#form.add(this.getQxObject("message"), { row: this.#row++, column: 0, colSpan: 2 });
      }
    }
    if (localize(trial)) {
      this.#addRow(localize(trial), [this.getQxObject("trial"), this.getQxObject("try")], true);
      this.#form.add(this.getQxObject("result"), { row: this.#row++, column: 1 });
    }
  }

  /**
   * @param {string} text
   * @param {qx.ui.core.Widget[]} widgets the first one takes the space that is left
   * @param {boolean} isRest whether the row appears after the look-up
   * @returns {qx.ui.basic.Label}
   */
  #addRow(text, widgets, isRest) {
    const label = new qx.ui.basic.Label(qx.bom.String.escape(text)).set({ rich: true, wrap: true, paddingTop: 6 });
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    widgets.forEach((widget, index) => row.add(widget, { flex: index ? 0 : 1 }));
    this.#form.add(label, { row: this.#row, column: 0 });
    this.#form.add(row, { row: this.#row++, column: 1 });
    if (isRest) {
      this.#rest.push(label, row);
    }
    return label;
  }

  /**
   * @param {string} text nothing is added if it is empty
   * @param {boolean} isRest
   */
  #addText(text, isRest) {
    if (text) {
      const label = new qx.ui.basic.Label(bibliograph.api.toHtml(text)).set({ rich: true, wrap: true, font: "small", textColor: "text-muted" });
      this.#form.add(label, { row: this.#row++, column: 1 });
      if (isRest) {
        this.#rest.push(label);
      }
    }
  }

  /**
   * Shows or hides everything except the address
   *
   * @param {boolean} isShown
   */
  #showRest(isShown) {
    const visibility = isShown ? "visible" : "excluded";
    [...this.#rest, this.getQxObject("save")].forEach(widget => widget.setVisibility(visibility));
    if (!isShown) {
      this.getQxObject("result").exclude();
      this.#showProblem("");
    }
  }

  /** @returns {Record<string, string>} */
  #getValues() {
    return Object.fromEntries([...this.#fields].map(([id, { input }]) => [id, input.getValue()]));
  }

  /**
   * @param {string} id
   */
  #onChange(id) {
    const { input } = this.#fields.get(id);
    input.setValid(true);
    const value = input.getValue();
    for (const [text, placeholder] of Object.entries(this.#placeholders[id] ?? {})) {
      if (!value.includes(placeholder) && value.includes(text)) {
        input.setValue(value.replace(text, () => placeholder));
        return;
      }
    }
  }

  // Actions

  /**
   * Runs something with a button, which is disabled meanwhile
   *
   * @param {qx.ui.form.Button} button
   * @param {() => Promise<void>} run
   * @param {(message: string) => void} fail shows an error
   * @returns {Promise<void>}
   */
  async #run(button, run, fail) {
    if (!button.isEnabled()) {
      return;
    }
    button.setEnabled(false);
    try {
      await run();
    } catch (error) {
      if (!this.isDisposed()) {
        fail(error.message);
      }
    }
    if (!this.isDisposed()) {
      button.setEnabled(true);
    }
  }

  /**
   * Lets the plugin complete the entry
   *
   * @returns {Promise<void>}
   */
  #lookUp() {
    const run = async () => {
      const { address } = this.#description;
      const found = await this.#handlers.lookUp({ [address]: this.#getValues()[address] });
      if (this.isDisposed()) {
        return;
      }
      // With the address that is stored, the user wants to see the choices, and not to lose what is there
      const isSame = this.#stored && found.values[address] === this.#stored[address];
      this.#placeholders = {};
      for (const [id, { input, label }] of this.#fields) {
        const { labels, choice_labels: choiceLabels } = this.#description.fields.find(field => field.id === id);
        input.setOptions(found.options[id] ?? []);
        if (id in found.values && (id === address || !isSame)) {
          input.setValue(found.values[id]);
        }
        const text = bibliograph.api.localize(input.hasOptions() && choiceLabels.en ? choiceLabels : labels);
        label.setValue(qx.bom.String.escape(text));
        input.getQxObject("button").getContentElement().setAttribute("aria-label", text);
      }
      this.getQxObject("result").exclude();
      this.#showRest(found.is_usable);
      this.#fields.get(address).input.setValid(found.is_usable);
      this.#showMessage(bibliograph.api.localize(found.message), found.is_complete, found.is_usable);
    };
    return this.#run(this.getQxObject("look-up"), run, message => this.#showMessage(message, false, false));
  }

  /**
   * Lets the plugin try the entry
   *
   * @returns {Promise<void>}
   */
  #tryOut() {
    const run = async () => {
      const text = this.getQxObject("trial").getValue() ?? "";
      if (!text.trim()) {
        this.getQxObject("trial").focus();
        return;
      }
      const trial = await this.#handlers.tryOut(this.#getValues(), text);
      if (this.isDisposed()) {
        return;
      }
      const problem = bibliograph.api.localize(trial.problem);
      for (const [id, { input }] of this.#fields) {
        input.setValid(!problem || id !== trial.field);
      }
      this.#placeholders = trial.placeholders;
      Object.keys(trial.placeholders).forEach(id => this.#onChange(id));
      this.#showResult(problem ? qx.bom.String.escape(problem) : this.#describe(trial), Boolean(problem));
    };
    return this.#run(this.getQxObject("try"), run, message => this.#showResult(qx.bom.String.escape(message), true));
  }

  /**
   * Stores the entry and closes the dialog
   *
   * @returns {Promise<void>}
   */
  #save() {
    const run = async () => {
      const values = this.#getValues();
      const missing = this.#description.fields.filter(({ id, required }) => required && !values[id]);
      missing.forEach(({ id }) => this.#fields.get(id).input.setValid(false));
      if (missing.length) {
        const names = missing.map(({ labels }) => bibliograph.api.localize(labels)).join(", ");
        throw new Error(this.tr("Please fill in: %1", names).toString());
      }
      await this.#handlers.save(values);
      this.close();
    };
    this.#showProblem("");
    return this.#run(this.getQxObject("save"), run, message => this.#showProblem(message));
  }

  // Messages

  /**
   * @param {string} text plain text
   * @param {boolean} isGood
   * @param {boolean} isUsable
   */
  #showMessage(text, isGood, isUsable) {
    this.getQxObject("message").set({
      label: qx.bom.String.escape(text),
      icon: isGood ? "@BootstrapIcons/check-lg/16" : "@BootstrapIcons/exclamation-triangle/16",
      textColor: isGood || isUsable ? null : "invalid",
      visibility: "visible"
    });
  }

  /**
   * @param {string} html
   * @param {boolean} isProblem
   */
  #showResult(html, isProblem) {
    const result = this.getQxObject("result");
    result.set({ value: html, textColor: isProblem ? "invalid" : null, visibility: "visible" });
    this.#scroll.scrollChildIntoViewY(result, "bottom", false);
  }

  /**
   * @param {string} text plain text. Empty: there is no problem
   */
  #showProblem(text) {
    this.getQxObject("problem").set({ value: qx.bom.String.escape(text), visibility: text ? "visible" : "excluded" });
  }

  /**
   * @param {Trial} trial
   * @returns {string} HTML
   */
  #describe({ total, results }) {
    const { escape } = qx.bom.String;
    const number = total.toLocaleString(qx.locale.Manager.getInstance().getLanguage());
    if (!results.length) {
      return escape(total ? this.tr("%1 found", number).toString() : this.tr("Nothing was found.").toString());
    }
    const lines = results.map(({ title, note }) => `<b>${escape(title)}</b> <span style="opacity: .7">${escape(note)}</span>`);
    return [escape(this.tr("%1 found, the first %2:", number, results.length).toString()), ...lines].join("<br>");
  }
}
