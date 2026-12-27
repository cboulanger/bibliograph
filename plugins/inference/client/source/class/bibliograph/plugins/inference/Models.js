/**
 * The choice of a language model, and what the user has used. Object IDs: `list`, `use`, `default` (for administrators),
 * `message`, `problems` and `usage`.
 *
 * @typedef {{id: string, name: string, free: boolean, own_key: boolean}} Model
 * @typedef {{models: Model[], problems: Array<{provider: string, message: string, needs_key: boolean}>, chosen: string|null,
 *   default: string|null}} Choice
 */
@qx.decorator.Class()
class Models extends qx.ui.container.Composite {
  /**
   * @param {object} options the functions show errors themselves
   * @param {(model: string|null) => Promise<void>} options.use chooses a model for the user. Null: the default
   * @param {(model: string) => Promise<void>} options.setDefault chooses the model for all who have chosen none
   */
  constructor({ use, setDefault }) {
    super(new qx.ui.layout.VBox(8));
    this.set({ padding: 5 });
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("list"), { flex: 1 });
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    buttons.add(this.getQxObject("use"));
    buttons.add(this.getQxObject("default"));
    this.add(buttons);
    this.add(this.getQxObject("problems"));
    this.add(this.getQxObject("usage"));
    this.getQxObject("use").addListener("execute", () => use(this.#selected()?.id ?? null));
    this.getQxObject("default").addListener("execute", () => setDefault(this.#selected().id));
    this.getQxObject("list").addListener("changeSelection", () => this.#update());
    this.#update();
  }

  /** @returns {qx.ui.form.List} */
  @qx.decorator.Object()
  list() {
    return new qx.ui.form.List().set({ height: 160 });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("use")
  useButton() {
    return new qx.ui.form.Button(this.tr("Use this model"));
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("default")
  defaultButton() {
    return new qx.ui.form.Button(this.tr("Default for all users")).set({ visibility: "excluded" });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  problems() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true, textColor: "text-muted" });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  usage() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true });
  }

  /**
   * @param {boolean} isAdmin
   */
  showButtons(isAdmin) {
    this.getQxObject("default").setVisibility(isAdmin ? "visible" : "excluded");
  }

  /** Shows that the providers are asked */
  showWaiting() {
    this.getQxObject("message").setValue(this.tr("Asking the providers for their models …"));
  }

  /**
   * @param {string} text why there is no choice
   */
  showError(text) {
    this.getQxObject("message").setValue(qx.bom.String.escape(text));
  }

  /**
   * @param {Choice} choice
   */
  showModels({ models, problems, chosen, default: standard }) {
    const nameOf = id => models.find(model => model.id === id)?.name ?? id;
    const list = this.getQxObject("list");
    list.removeAll().forEach(item => item.destroy());
    const add = (label, model) => list.add(new qx.ui.form.ListItem(label, null, model));
    add(standard ? this.tr("Default: %1", nameOf(standard)) : this.tr("Default: none"), null);
    for (const model of models) {
      const remark = model.own_key ? this.tr("your own key") : model.free ? this.tr("free") : "";
      add(remark ? `${model.name} (${remark})` : model.name, model);
    }
    const items = list.getChildren();
    list.setSelection([items.find(item => (item.getModel()?.id ?? null) === chosen) ?? items[0]]);
    const used = chosen ?? standard;
    this.getQxObject("message").setValue(
      used ?
        this.tr("You use the model %1.", qx.bom.String.escape(nameOf(used))) :
        this.tr("No model is chosen, so functions that need one do not work.")
    );
    const lines = problems.map(({ provider, message, needs_key: needsKey }) =>
      needsKey ? this.tr("%1: store your key on the page “Passwords and keys”.", provider) : `${provider}: ${message}`
    );
    this.getQxObject("problems").set({
      value: lines.map(line => qx.bom.String.escape(String(line))).join("<br>"),
      visibility: lines.length ? "visible" : "excluded"
    });
    this.#update();
  }

  /**
   * @param {Array<{calls: number, input_tokens: number, output_tokens: number}>} rows of the last 30 days
   */
  showUsage(rows) {
    const sum = name => rows.reduce((total, row) => total + row[name], 0);
    this.getQxObject("usage").setValue(
      this.tr("Your usage in the last 30 days: requests %1, tokens %2.", sum("calls"), sum("input_tokens") + sum("output_tokens"))
    );
  }

  /** @returns {Model|null|undefined} null for the entry with the default */
  #selected() {
    return this.getQxObject("list").getSelection()[0]?.getModel();
  }

  /** Switches the buttons on or off */
  #update() {
    this.getQxObject("use").setEnabled(this.#selected() !== undefined);
    this.getQxObject("default").setEnabled(Boolean(this.#selected()));
  }
}
