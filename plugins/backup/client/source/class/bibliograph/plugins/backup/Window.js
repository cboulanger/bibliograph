/**
 * A window with the snapshots of a library. Object IDs: `list`, `message`, `create`, `restore`, `delete` and `close`, below
 * `application/workspace/references/backup`.
 *
 * @typedef {{id: string, created: string, reason: "manual"|"automatic"|"before-restore", size: number}} Snapshot
 *
 * @ignore(Intl.DateTimeFormat)
 */
@qx.decorator.Class({ name: "bibliograph.plugins.backup.Window" })
class Window extends qx.ui.window.DetachableWindow {
  #options;

  /** @type {PromiseWithResolvers<void>} */
  #closed = Promise.withResolvers();

  /** Whether the server is working on something */
  #busy = false;

  /**
   * @param {object} options
   * @param {string} options.library its name
   * @param {Snapshot[]} options.snapshots
   * @param {bibliograph.Context["dialogs"]} options.dialogs
   * @param {() => Promise<Snapshot[]>} options.load
   * @param {() => Promise<Snapshot>} options.create
   * @param {(id: string) => Promise<void>} options.restore
   * @param {(id: string) => Promise<void>} options.remove
   */
  constructor(options) {
    super(qx.locale.Manager.tr("Backups of “%1”", options.library));
    this.#options = options;
    this.set({
      layout: new qx.ui.layout.VBox(8),
      modal: true,
      showMinimize: false,
      width: 520,
      height: 400,
      contentPadding: 10
    });
    this.add(this.getQxObject("list"), { flex: 1 });
    this.add(this.getQxObject("message"));
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    ["create", "restore", "delete"].forEach(id => buttons.add(this.getQxObject(id)));
    buttons.add(new qx.ui.core.Spacer(), { flex: 1 });
    buttons.add(this.getQxObject("close"));
    this.add(buttons);
    this.#show(options.snapshots);

    this.addListener("appear", () => this.center());
    this.addListener("close", () => this.#closed.resolve());
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Escape") {
        this.close();
      }
    });
  }

  /**
   * Opens the window
   *
   * @returns {Promise<void>} when it was closed
   */
  untilClosed() {
    this.open();
    return this.#closed.promise;
  }

  /** @returns {qx.ui.form.List} */
  @qx.decorator.Object()
  list() {
    const list = new qx.ui.form.List();
    list.addListener("changeSelection", () => this.#update());
    return list;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label("");
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("create")
  createButton() {
    return this.#button(this.tr("Create backup"), async () => {
      await this.#options.create();
      this.#show(await this.#options.load());
      this.#report(this.tr("The backup was created."));
    });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("restore")
  restoreButton() {
    return this.#button(this.tr("Restore"), async () => {
      const snapshot = this.#selected();
      const question = this.tr("Replace the whole content of the library by that of %1? The present content is saved before, so you can go back.", Window.#time(snapshot));
      if (await this.#options.dialogs.confirm(question)) {
        this.#report(this.tr("Restoring …"));
        await this.#options.restore(snapshot.id);
        this.#show(await this.#options.load());
        this.#report(this.tr("The library was restored."));
      }
    });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("delete")
  deleteButton() {
    return this.#button(this.tr("Delete"), async () => {
      const snapshot = this.#selected();
      if (await this.#options.dialogs.confirm(this.tr("Delete the backup of %1 for good?", Window.#time(snapshot)))) {
        await this.#options.remove(snapshot.id);
        this.#show(await this.#options.load());
        this.#report("");
      }
    });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("close")
  closeButton() {
    const button = new qx.ui.form.Button(this.tr("Close"));
    button.addListener("execute", () => this.close());
    return button;
  }

  /** @returns {Snapshot|undefined} */
  #selected() {
    return this.getQxObject("list").getSelection()[0]?.getModel();
  }

  /**
   * @param {Snapshot[]} snapshots
   */
  #show(snapshots) {
    if (this.isDisposed()) {
      return;
    }
    const reasons = {
      manual: this.tr("made by hand"),
      automatic: this.tr("made regularly"),
      "before-restore": this.tr("before restoring another one")
    };
    const list = this.getQxObject("list");
    list.removeAll().forEach(item => item.destroy());
    for (const snapshot of snapshots) {
      const size = `${Math.max(0.1, snapshot.size / 1e6).toFixed(1)} MB`;
      list.add(new qx.ui.form.ListItem(`${Window.#time(snapshot)}, ${reasons[snapshot.reason]}, ${size}`, null, snapshot));
    }
    // The user has to choose
    list.resetSelection();
    this.#report(snapshots.length ? "" : this.tr("There are no backups yet."));
    this.#update();
  }

  /** Switches the buttons on or off */
  #update() {
    const enabled = !this.#busy && Boolean(this.#selected());
    this.getQxObject("create").setEnabled(!this.#busy);
    this.getQxObject("restore").setEnabled(enabled);
    this.getQxObject("delete").setEnabled(enabled);
  }

  /**
   * @param {string} label
   * @param {() => Promise<void>} execute only one can run at a time. Errors are shown in the window
   * @returns {qx.ui.form.Button}
   */
  #button(label, execute) {
    const button = new qx.ui.form.Button(label);
    button.addListener("execute", async () => {
      this.#busy = true;
      this.#update();
      try {
        await execute();
      } catch (error) {
        this.#report(error.message, true);
      } finally {
        this.#busy = false;
        if (!this.isDisposed()) {
          this.#update();
        }
      }
    });
    return button;
  }

  /**
   * @param {string} text
   * @param {boolean} [isError]
   */
  #report(text, isError = false) {
    if (!this.isDisposed()) {
      this.getQxObject("message").set({ value: text, textColor: isError ? "invalid" : null });
    }
  }

  /**
   * @param {Snapshot} snapshot
   * @returns {string} date and time in the language of the user
   */
  static #time({ created }) {
    const language = qx.locale.Manager.getInstance().getLanguage();
    return new Intl.DateTimeFormat(language, { dateStyle: "medium", timeStyle: "medium" }).format(new Date(created));
  }
}
