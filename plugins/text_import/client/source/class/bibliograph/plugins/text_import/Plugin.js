/**
 * The client side: an entry in the menu "Import", with a window to find references in a text.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.text_import.api.state;

  /** The server stores no more at once */
  static BATCH_SIZE = 100;

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.importMenu)
  importActions() {
    const { state } = bibliograph.plugins.text_import.api;
    const { editable } = bibliograph.plugins.references.api.state;
    const { allowed } = bibliograph.plugins.inference.api.state;
    const isPossible = values => values.editable && values.allowed && !values.progress;
    this.window = new bibliograph.plugins.text_import.Window({
      read: this.context.command({
        label: this.tr("Find references"),
        when: { keys: [editable, allowed, state.progress], test: isPossible },
        execute: () => this.readInput()
      }),
      add: this.context.command({
        label: this.tr("Add the selected ones to the library"),
        when: {
          keys: [state.found, editable, allowed, state.progress],
          test: values => isPossible(values) && Boolean(values.found?.items.length)
        },
        execute: () => this.importSelected()
      })
    });
    this.context.onStop(() => this.window.destroy());
    const open = this.context.command({
      label: this.tr("From text or a PDF …"),
      when: { keys: [editable], test: values => values.editable },
      execute: () => this.window.open()
    });
    this.button = new qx.ui.menu.Button(null, null, open);
    this.button.addOwnedQxObject(this.window, "window");
    return [{ id: "text_import", widget: this.button, order: -5 }];
  }

  // State

  /**
   * Without the permission, users see nothing of this
   *
   * @param {{allowed: boolean}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.inference.api.state.allowed)
  offer({ allowed }) {
    this.button.setVisibility(allowed ? "visible" : "excluded");
  }

  /**
   * @param {{progress: string}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.text_import.api.state.progress)
  showProgress({ progress }) {
    if (progress) {
      this.window.showMessage(progress);
    }
  }

  /**
   * @param {{found: {items: Array<Record<string, unknown>>, problems: string[]}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.text_import.api.state.found)
  showFound({ found }) {
    if (!found) {
      return;
    }
    const { labels } = this.context.get(bibliograph.plugins.references.api.state.info)?.schema ?? {};
    const types = (labels?.[qx.locale.Manager.getInstance().getLanguage()] ?? labels?.en)?.types ?? {};
    this.window.showItems(found.items, type => types[type] ?? type);
    const summary = found.items.length ?
      this.tr("%1 references were found. Please compare them with the text: language models make mistakes. Click on a row to leave it out.", found.items.length) :
      this.tr("No references were found.");
    this.window.showMessage([summary, ...found.problems].join(" "));
  }

  // Actions

  /**
   * @param {{text: string}|{file: File, pages: string}} input
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.text_import.api.actions.read)
  async read(input, { set }) {
    const library = this.context.get(bibliograph.api.state.library);
    await this.#work(set, this.tr("Preparing …"), async () => {
      const { job, model } = await (input.file ?
        this.context.request("read_file", { library, pages: input.pages, body: input.file }) :
        this.context.request("read_text", { library, body: { text: input.text } }));
      const working = this.tr("%1 is reading. This can take some minutes.", model).toString();
      set({ progress: working });
      const found = await this.context.waitForJob(job, ({ done, total }) => {
        if (total > 1) {
          set({ progress: `${working} ${this.tr("Parts that are done: %1 of %2", done, total)}` });
        }
      });
      set({ found });
    });
  }

  /**
   * @param {Array<Record<string, unknown>>} items
   * @param {{set: Function}} helpers
   * @returns {Promise<{keys: string[], problems: string[]}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.text_import.api.actions.import)
  async import(items, { set }) {
    const result = { keys: [], problems: [] };
    await this.#work(set, this.tr("Adding the references …"), async () => {
      for (let start = 0; start < items.length; start += Plugin.BATCH_SIZE) {
        const batch = items.slice(start, start + Plugin.BATCH_SIZE).map(item => ({ item }));
        const { keys, problems } = await this.context.call(bibliograph.plugins.sources.api.actions.import, batch);
        result.keys.push(...keys);
        result.problems.push(...problems);
      }
    });
    return result;
  }

  /**
   * Finds the references in what the user has entered
   *
   * @returns {Promise<void>}
   */
  async readInput() {
    const input = this.window.getInput();
    if (!input) {
      this.window.showMessage(this.tr("Please enter a text or choose a PDF."));
      return;
    }
    try {
      await this.context.call(bibliograph.plugins.text_import.api.actions.read, input);
    } catch (error) {
      if (!this.context.signal.aborted) {
        this.window.showMessage(error.message);
      }
    }
  }

  /**
   * Adds the selected references to the library and tells about it
   *
   * @returns {Promise<void>}
   */
  async importSelected() {
    const selected = this.window.getSelectedItems();
    if (!selected.length) {
      this.window.showMessage(this.tr("Please select the references that you want to add."));
      return;
    }
    const { keys, problems } = await this.context.call(bibliograph.plugins.text_import.api.actions.import, selected);
    this.window.showMessage([this.tr("%1 references were added to the library.", keys.length), ...problems].join(" "));
  }

  /**
   * Tells the interface that something is under way
   *
   * @param {Function} set
   * @param {string} progress
   * @param {() => Promise<void>} run
   * @returns {Promise<void>}
   */
  async #work(set, progress, run) {
    set({ progress: progress.toString() });
    try {
      await run();
    } finally {
      if (!this.context.signal.aborted) {
        set({ progress: "" });
      }
    }
  }
}
