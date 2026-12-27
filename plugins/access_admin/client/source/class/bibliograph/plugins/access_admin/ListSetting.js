/**
 * A setting that is a list of entries. Those that the plugin brings along can only be switched on and off, others can be
 * added, changed and removed. Each change is stored at once.
 *
 * Object IDs: `add`; for each entry `enabled-<id>`, and for those of the administrators `edit-<id>` and `remove-<id>`; `undo`
 * after an entry was removed; `dialog` while it is open, see {@link bibliograph.plugins.access_admin.EntryDialog}.
 *
 * @typedef {{id: string, labels: Record<string, string>, choice_labels: Record<string, string>, help: Record<string, string>,
 *   example: Record<string, string>, required: boolean}} EntryField
 * @typedef {{id: string, values: Record<string, string>, enabled: boolean}} Entry
 * @typedef {{fields: EntryField[], name: string, address: string, add: Record<string, string>, edit: Record<string, string>,
 *   known: Entry[], can_look_up: boolean, trial: Record<string, string>}} EntryList see the class of the same name on the server
 * @typedef {{own: Entry[], enabled: Record<string, boolean>}} Value
 * @typedef {{save: (value: Value) => Promise<void>,
 *   lookUp: (values: Record<string, string>) => Promise<bibliograph.plugins.access_admin.EntryDialog.LookUp>,
 *   tryOut: (values: Record<string, string>, text: string) => Promise<bibliograph.plugins.access_admin.EntryDialog.Trial>,
 *   attempt: (run: () => Promise<void>) => Promise<void>}} Handlers `attempt` runs something and shows its errors
 */
@qx.decorator.Class()
class ListSetting extends qx.ui.container.Composite {
  /** @type {EntryList} */
  #description;

  /** @type {Value} what is stored */
  #value;

  /** @type {Handlers} */
  #handlers;

  /** @type {Promise<void>} the last change. Changes are made one after the other, because each contains the whole list */
  #last = Promise.resolve();

  /** @type {{entry: Entry, enabled?: boolean}|null} what "Undo" brings back */
  #removed = null;

  /** @type {string[]} object IDs in the rows */
  #named = [];

  #rows = new qx.ui.container.Composite(new qx.ui.layout.VBox()).set({ decorator: "box" });

  /**
   * @param {{labels: Record<string, string>, help: Record<string, string>, entries: EntryList}} field
   * @param {Value} value
   * @param {Handlers} handlers
   */
  constructor(field, value, handlers) {
    super(new qx.ui.layout.VBox(8));
    const { localize, toHtml } = bibliograph.api;
    this.#description = field.entries;
    this.#value = value;
    this.#handlers = handlers;
    const header = new qx.ui.container.Composite(new qx.ui.layout.HBox(6)).set({ paddingTop: 12 });
    header.add(new qx.ui.basic.Label(localize(field.labels)).set({ font: "bold", alignY: "middle" }));
    header.add(new qx.ui.core.Spacer(), { flex: 1 });
    header.add(this.getQxObject("add"));
    this.add(header);
    const help = localize(field.help);
    if (help) {
      this.add(new qx.ui.basic.Label(toHtml(help)).set({ rich: true, wrap: true, textColor: "text-muted" }));
    }
    this.add(this.#rows);
    this.add(this.getQxObject("removed"));
    this.#show();
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("add")
  addButton() {
    const label = `${bibliograph.api.localize(this.#description.add)} …`;
    const button = new qx.ui.form.Button(label, "@BootstrapIcons/plus-lg/14");
    button.addListener("execute", () => this.#edit(null));
    return button;
  }

  /** @returns {qx.ui.container.Composite} tells what was removed */
  @qx.decorator.Object()
  removed() {
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(8)).set({ visibility: "excluded" });
    const label = new qx.ui.basic.Label().set({ alignY: "middle" });
    label.getContentElement().setAttribute("role", "status");
    row.add(label);
    row.addOwnedQxObject(label, "message");
    row.add(this.getQxObject("undo"));
    return row;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  undo() {
    const button = new qx.ui.form.Button(this.tr("Undo"));
    button.addListener("execute", () => {
      const { entry, enabled } = this.#removed;
      this.#change(({ own, enabled: states }) => ({
        own: [...own, entry],
        enabled: enabled === undefined ? states : { ...states, [entry.id]: enabled }
      }));
    });
    return button;
  }

  /**
   * Stores a change and shows the result
   *
   * @param {(value: Value) => Value} update returns the new list, and leaves the old one as it is
   * @param {{entry: Entry, enabled?: boolean}|null} [removed] what the change removes
   * @returns {Promise<void>} an error means that nothing was changed
   */
  #store(update, removed = null) {
    const result = this.#last.then(async () => {
      const value = update(this.#value);
      await this.#handlers.save(value);
      this.#value = value;
      this.#removed = removed;
    });
    this.#last = result.catch(() => {});
    return result;
  }

  /**
   * Like {@link #store}, but shows an error to the user
   *
   * @param {(value: Value) => Value} update
   * @param {{entry: Entry, enabled?: boolean}|null} [removed]
   * @returns {Promise<void>}
   */
  async #change(update, removed) {
    await this.#handlers.attempt(async () => {
      try {
        await this.#store(update, removed);
      } finally {
        this.#show();
      }
    });
  }

  /**
   * @param {Entry} entry
   * @param {boolean} enabled
   * @returns {Promise<void>}
   */
  async #switch(entry, enabled) {
    await this.#handlers.attempt(async () => {
      try {
        await this.#store(value => ({ ...value, enabled: { ...value.enabled, [entry.id]: enabled } }));
        this.#showRemoved();
      } catch (error) {
        // The tick is wrong now
        this.#show();
        throw error;
      }
    });
  }

  /**
   * @param {Entry} entry
   * @returns {Promise<void>}
   */
  #remove(entry) {
    const removed = { entry, enabled: this.#value.enabled[entry.id] };
    return this.#change(
      ({ own, enabled }) => ({
        own: own.filter(({ id }) => id !== entry.id),
        enabled: Object.fromEntries(Object.entries(enabled).filter(([id]) => id !== entry.id))
      }),
      removed
    );
  }

  /**
   * Opens the dialog
   *
   * @param {Entry|null} entry null for a new one
   */
  #edit(entry) {
    const { lookUp, tryOut } = this.#handlers;
    const save = async values => {
      await this.#store(({ own, enabled }) => ({
        own: entry ? own.map(each => (each.id === entry.id ? { ...each, values } : each)) : [...own, { id: this.#createId(values[this.#description.name]), values, enabled: true }],
        enabled
      }));
      this.#show();
    };
    const dialog = new bibliograph.plugins.access_admin.EntryDialog(this.#description, entry?.values ?? null, { save, lookUp, tryOut });
    this.addOwnedQxObject(dialog, "dialog");
    dialog.addListenerOnce("close", () => {
      this.removeOwnedQxObject(dialog);
      // The event is still being handled
      qx.event.Timer.once(dialog.destroy, dialog, 0);
    });
    this.getApplicationRoot().add(dialog);
    dialog.open();
  }

  /**
   * @param {string} name
   * @returns {string} an ID that no other entry has, similar to the name
   */
  #createId(name) {
    // Accents are separate characters after `normalize`, so that they can be left out
    const plain = name.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
    const letters = [...plain].map(letter => (/[a-z0-9]/.test(letter) ? letter : " ")).join("");
    const start = letters.split(" ").filter(Boolean).join("-").slice(0, 50) || "entry";
    const ids = new Set([...this.#description.known, ...this.#value.own].map(({ id }) => id));
    let id = start;
    for (let number = 2; ids.has(id); number++) {
      id = `${start}-${number}`;
    }
    return id;
  }

  /** Shows the present entries by name */
  #show() {
    if (this.isDisposed()) {
      return;
    }
    this.#named.forEach(id => this.removeOwnedQxObject(id));
    this.#named = [];
    this.#rows.removeAll().forEach(row => row.destroy());
    const { known, name } = this.#description;
    const entries = [...known.map(entry => ({ entry, isOwn: false })), ...this.#value.own.map(entry => ({ entry, isOwn: true }))];
    entries
      .sort((a, b) => a.entry.values[name].localeCompare(b.entry.values[name]))
      .forEach(({ entry, isOwn }, index) => {
        const isLast = index === entries.length - 1;
        this.#rows.add(this.#createRow(entry, isOwn).set({ decorator: isLast ? null : "border-bottom" }));
      });
    this.#rows.setVisibility(entries.length ? "visible" : "excluded");
    this.#showRemoved();
  }

  /** Shows or hides the button "Undo" */
  #showRemoved() {
    const row = this.getQxObject("removed");
    row.setVisibility(this.#removed ? "visible" : "excluded");
    if (this.#removed) {
      row.getQxObject("message").setValue(this.tr("“%1” was removed.", this.#removed.entry.values[this.#description.name]));
    }
  }

  /**
   * @param {Entry} entry
   * @param {boolean} isOwn
   * @returns {qx.ui.container.Composite}
   */
  #createRow(entry, isOwn) {
    const { name, address } = this.#description;
    const { id, values } = entry;
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(8)).set({ padding: [6, 10] });
    const enabled = new qx.ui.form.CheckBox().set({ value: this.#value.enabled[id] ?? entry.enabled, alignY: "middle" });
    enabled.getContentElement().setAttribute("aria-label", values[name]);
    enabled.addListener("changeValue", event => this.#switch(entry, event.getData()));
    row.add(this.#name(`enabled-${id}`, enabled));

    const texts = new qx.ui.container.Composite(new qx.ui.layout.VBox(1));
    const title = new qx.ui.basic.Label(values[name]).set({ font: "bold", cursor: "pointer" });
    title.addListener("tap", () => enabled.toggleValue());
    texts.add(title);
    const notes = [window.URL.parse(values[address] ?? "")?.host, isOwn ? this.tr("added here").toString() : null].filter(Boolean);
    if (notes.length) {
      texts.add(new qx.ui.basic.Label(notes.join(" · ")).set({ font: "small", textColor: "text-muted" }));
    }
    row.add(texts, { flex: 1 });

    if (isOwn) {
      const add = (action, icon, toolTipText, execute) => {
        const button = new qx.ui.form.Button(null, icon).set({ appearance: "flat-button", alignY: "middle", allowGrowY: false, toolTipText });
        button.getContentElement().setAttribute("aria-label", String(toolTipText));
        button.addListener("execute", execute);
        row.add(this.#name(`${action}-${id}`, button));
      };
      add("edit", "@BootstrapIcons/pencil/14", this.tr("Edit"), () => this.#edit(entry));
      add("remove", "@BootstrapIcons/trash/14", this.tr("Remove"), () => this.#remove(entry));
    }
    return row;
  }

  /**
   * @template {qx.ui.core.Widget} W
   * @param {string} id
   * @param {W} widget
   * @returns {W}
   */
  #name(id, widget) {
    this.addOwnedQxObject(widget, id);
    this.#named.push(id);
    return widget;
  }
}
