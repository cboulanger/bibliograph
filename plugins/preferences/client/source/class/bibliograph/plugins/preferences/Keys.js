/**
 * The window in which users store their own keys for other services. Object IDs: `services`, `remove-all` and `close`. In
 * `services`, each service has a field with its ID, and the buttons `save-<ID>` and `remove-<ID>`.
 *
 * @typedef {{id: string, labels: Record<string, string>, scope: string, description: Record<string, string>,
 *   help_url: string, stored: boolean}} Service
 */
@qx.decorator.Class()
class Keys extends bibliograph.Window {
  #createCommand;

  #save;

  #remove;

  /** @type {Service[]} */
  #services = [];

  /** @type {Map<string, qx.ui.form.PasswordField>} by the IDs of the services */
  #fields = new Map();

  /** What the rows were made for */
  #built = "";

  /**
   * @param {object} options
   * @param {(options: object) => qx.ui.command.Command} options.createCommand see
   *   {@link bibliograph.Context#command}
   * @param {qx.ui.command.Command} options.removeAll
   * @param {(service: string, value: string) => Promise<void>} options.save
   * @param {(service: string) => Promise<void>} options.remove
   */
  constructor({ createCommand, removeAll, save, remove }) {
    super(qx.locale.Manager.tr("API keys"));
    this.#createCommand = createCommand;
    this.#save = save;
    this.#remove = remove;
    this.set({ layout: new qx.ui.layout.VBox(12), width: 540, height: 440, showMinimize: false, contentPadding: 10 });
    this.addListener("appear", () => this.center());
    this.addListener("close", () => this.#fields.forEach(field => field.setValue("")));
    const text = this.tr(
      "Some functions use services for which you need a key of your own. Your keys are stored encrypted, are never shown again, and are used only for what you do yourself."
    );
    this.add(new qx.ui.basic.Label(text).set({ rich: true, wrap: true }));
    this.list = new qx.ui.container.Composite(new qx.ui.layout.VBox(16)).set({ paddingRight: 5 });
    this.getQxObject("services").add(this.list);
    this.add(this.getQxObject("services"), { flex: 1 });
    this.getQxObject("remove-all").setCommand(removeAll);
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    buttons.add(this.getQxObject("remove-all"));
    buttons.add(new qx.ui.core.Spacer(), { flex: 1 });
    buttons.add(this.getQxObject("close"));
    this.add(buttons);
    qx.locale.Manager.getInstance().addListener("changeLocale", this.#show, this);
  }

  /** @returns {qx.ui.container.Scroll} */
  @qx.decorator.Object()
  services() {
    return new qx.ui.container.Scroll();
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("remove-all")
  removeAllButton() {
    return new qx.ui.form.Button();
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("close")
  closeButton() {
    const button = new qx.ui.form.Button(this.tr("Close"));
    button.addListener("execute", () => this.close());
    return button;
  }

  /**
   * @param {Service[]} services
   */
  showServices(services) {
    this.#services = services;
    this.#show();
  }

  /** Updates the rows. They are made again only if they are others, so that nothing is lost that the user is entering */
  #show() {
    const texts = this.#services.map(({ id, labels, description, help_url: helpUrl }) => ({
      id,
      label: bibliograph.api.localize(labels),
      description: bibliograph.api.localize(description),
      helpUrl
    }));
    const wanted = JSON.stringify(texts);
    if (wanted !== this.#built) {
      this.#built = wanted;
      this.#build(texts);
    }
    for (const { id, stored } of this.#services) {
      this.#fields.get(id).setPlaceholder(stored ? this.tr("Stored. Enter a new key to replace it") : this.tr("Enter your key"));
    }
  }

  /**
   * @param {Array<{id: string, label: string, description: string, helpUrl: string}>} services
   */
  #build(services) {
    const owner = this.getQxObject("services");
    [...(owner.getOwnedQxObjects() ?? [])].forEach(widget => owner.removeOwnedQxObject(widget));
    this.#fields.clear();
    this.list.removeAll().forEach(widget => widget.destroy());
    if (!services.length) {
      this.list.add(new qx.ui.basic.Label(this.tr("None of the active plugins needs a key of yours.")).set({ rich: true }));
    }
    services.forEach(service => this.list.add(this.#createRow(service)));
  }

  /**
   * @param {{id: string, label: string, description: string, helpUrl: string}} service
   * @returns {qx.ui.container.Composite}
   */
  #createRow({ id, label, description, helpUrl }) {
    const owner = this.getQxObject("services");
    const row = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    const escape = text => qx.bom.String.escape(String(text));
    const heading = new qx.ui.container.Composite(new qx.ui.layout.HBox(10));
    heading.add(new qx.ui.basic.Label(label).set({ font: "bold" }), { flex: 1 });
    if (helpUrl) {
      const link = `<a href="${escape(helpUrl)}" target="_blank" rel="noopener noreferrer" style="color: inherit">${escape(this.tr("Get a key"))}</a>`;
      heading.add(new qx.ui.basic.Label(link).set({ rich: true, textColor: "link" }));
    }
    row.add(heading);

    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    const field = new qx.ui.form.PasswordField();
    // The browser must not fill in the password for Bibliograph
    field.getContentElement().setAttribute("autocomplete", "new-password");
    const save = this.#createCommand({
      label: this.tr("Save"),
      execute: async () => {
        const value = (field.getValue() ?? "").trim();
        if (value) {
          await this.#save(id, value);
          field.setValue("");
        }
      }
    });
    const remove = this.#createCommand({
      label: this.tr("Remove"),
      execute: () => this.#remove(id),
      when: {
        keys: [bibliograph.plugins.preferences.api.state.secrets],
        test: ({ secrets }) => secrets.some(service => service.id === id && service.stored)
      }
    });
    field.addListener("keypress", event => event.getKeyIdentifier() === "Enter" && save.execute());
    const saveButton = new qx.ui.form.Button(null, null, save);
    const removeButton = new qx.ui.form.Button(null, null, remove);
    line.add(field, { flex: 1 });
    line.add(saveButton);
    line.add(removeButton);
    row.add(line);
    owner.addOwnedQxObject(field, id);
    owner.addOwnedQxObject(saveButton, `save-${id}`);
    owner.addOwnedQxObject(removeButton, `remove-${id}`);
    this.#fields.set(id, field);

    if (description) {
      row.add(new qx.ui.basic.Label(escape(description)).set({ rich: true, wrap: true, textColor: "text-muted" }));
    }
    return row;
  }

  /** The manager of the languages lives longer than the window */
  destruct() {
    qx.locale.Manager.getInstance().removeListener("changeLocale", this.#show, this);
  }
}
