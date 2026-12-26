/* global URL, Blob, TextDecoder */
/**
 * The client side: buttons to import a file and to save items as a file.
 *
 * @ignore(URL)
 * @ignore(Blob)
 * @ignore(TextDecoder)
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.import_export.api.state;

  /** Longer lists of problems do not fit on the screen */
  static SHOWN_PROBLEMS = 10;

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.importMenu)
  importActions() {
    const { api } = bibliograph.plugins.import_export;
    const { state } = bibliograph.plugins.references.api;
    const importCommand = this.context.command({
      label: this.tr("From a file …"),
      when: { keys: [state.editable, api.state.progress], test: ({ editable, progress }) => editable && !progress },
      execute: () => this.chooseFile()
    });
    return [{ id: "import_export", widget: new qx.ui.menu.Button(null, null, importCommand), order: -10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  exportActions() {
    this.exportButton = new qx.ui.menu.Button(this.tr("Export"));
    return [{ id: "import_export", widget: this.exportButton, order: 15 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.status)
  status() {
    const label = new qx.ui.basic.Label();
    this.context.bind(bibliograph.plugins.import_export.api.state.progress, label, "value");
    return [{ id: "import_export", widget: label }];
  }

  /**
   * @param {{user: Record<string, unknown>|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{id: string, label: string, extensions: string[], can_read: boolean}>>|Array<never>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.import_export.api.state.formats, [bibliograph.api.state.user])
  loadFormats({ user }, { signal }) {
    return user ? this.context.request("list_formats", {}, { signal }) : [];
  }

  /**
   * @param {{formats: Array<{id: string, label: string}>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.import_export.api.state.formats)
  offerFormats({ formats }) {
    const { state } = bibliograph.plugins.references.api;
    this.exportButton.getOwnedQxObjects().forEach(button => this.exportButton.removeOwnedQxObject(button));
    this.exportButton.getMenu()?.destroy();
    const menu = new qx.ui.menu.Menu();
    this.exportButton.setMenu(menu);
    const add = (id, options) => {
      const button = new qx.ui.menu.Button(null, null, this.context.command(options));
      menu.add(button);
      this.exportButton.addOwnedQxObject(button, id);
    };
    formats.forEach(({ id: format, label }, index) => {
      if (index) {
        menu.addSeparator();
      }
      add(`${format}-selection`, {
        label: this.tr("Selected items as %1", label),
        when: { keys: [state.selection], test: ({ selection }) => selection.length > 0 },
        execute: () => this.saveFile({ format, items: this.context.get(state.selection) })
      });
      add(`${format}-shown`, {
        label: this.tr("All items in the table as %1", label),
        when: { keys: [state.info], test: ({ info }) => Boolean(info) },
        execute: () => this.saveFile({ format, query: this.context.get(state.query) })
      });
    });
  }

  /**
   * @param {{name: string, text: string, format?: string, folder?: string, new_folder?: string}} file
   * @param {{set: Function}} helpers
   * @returns {Promise<{library: string, imported: number, folder: string|null, problems: string[], more_problems: number}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.import_export.api.actions.import)
  async import(file, { set }) {
    const library = this.context.get(bibliograph.api.state.library);
    set({ progress: this.tr("Reading the file …").toString() });
    try {
      const { job } = await this.context.request("import_file", { library, body: file });
      return await this.context.waitForJob(job, ({ done, total }) => {
        if (total) {
          set({ progress: this.tr("Import: %1 of %2", done, total).toString() });
        }
      });
    } finally {
      if (!this.context.signal.aborted) {
        set({ progress: "" });
      }
    }
  }

  /**
   * @param {{format: string, items?: string[], query?: Record<string, unknown>}} what
   * @returns {Promise<{name: string, media_type: string, text: string, total: number}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.import_export.api.actions.export)
  export(what) {
    return this.context.request("export_items", { library: this.context.get(bibliograph.api.state.library), body: what });
  }

  /** Lets the user choose a file, and imports it */
  chooseFile() {
    // `qx.ui.form.FileSelectorButton` cannot be enabled after it has appeared
    this.fileInput = document.createElement("input");
    this.fileInput.type = "file";
    const formats = this.context.get(bibliograph.plugins.import_export.api.state.formats);
    this.fileInput.accept = formats.filter(format => format.can_read).flatMap(({ extensions }) => extensions).join(",");
    this.fileInput.addEventListener("change", () => {
      const [file] = this.fileInput.files;
      if (file) {
        this.#attempt(() => this.importFile(file));
      }
    });
    this.fileInput.click();
  }

  /**
   * Asks where the items should go, imports a file and tells about the result
   *
   * @param {File} file
   * @returns {Promise<void>}
   */
  async importFile(file) {
    const { state, actions } = bibliograph.plugins.references.api;
    const library = this.context.get(bibliograph.api.state.library);
    const { folder } = this.context.get(state.query);
    const text = await Plugin.#read(file);
    const newFolder = file.name.replace(/\.[^.]*$/, "") || file.name;
    const choice = await this.context.dialogs.choose(this.tr("Where should the items of “%1” go?", file.name), [
      { id: "cancel", label: this.tr("Do not import") },
      { id: "here", label: folder ? this.tr("Open folder") : this.tr("Library, without a folder") },
      { id: "folder", label: this.tr("New folder “%1”", newFolder) }
    ]);
    if (choice === "cancel" || library !== this.context.get(bibliograph.api.state.library)) {
      return;
    }
    const result = await this.context.call(bibliograph.plugins.import_export.api.actions.import, {
      name: file.name,
      text,
      folder: folder ?? null,
      new_folder: choice === "folder" ? newFolder : null
    });
    if (library === this.context.get(bibliograph.api.state.library)) {
      await this.context.call(actions.show, result.folder ? { folder: result.folder } : {});
    }
    const shown = result.problems.slice(0, Plugin.SHOWN_PROBLEMS);
    const more = result.problems.length - shown.length + result.more_problems;
    const lines = [this.tr("%1 items were imported.", result.imported)];
    if (shown.length) {
      lines.push("", this.tr("Please check:"), ...shown, more ? this.tr("… and %1 more", more) : "");
    }
    await this.context.dialogs.alert(lines.join("\n"));
  }

  /**
   * Exports items and lets the browser save the file
   *
   * @param {{format: string, items?: string[], query?: Record<string, unknown>}} what
   * @returns {Promise<void>}
   */
  async saveFile(what) {
    const { name, media_type: type, text } = await this.context.call(
      bibliograph.plugins.import_export.api.actions.export,
      what
    );
    const url = URL.createObjectURL(new Blob([text], { type }));
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  /**
   * Reads a text file. Old files are often in Windows-1252, which can contain everything that is not valid UTF-8
   *
   * @param {File} file
   * @returns {Promise<string>}
   */
  static async #read(file) {
    const bytes = await file.arrayBuffer();
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
      return new TextDecoder("windows-1252").decode(bytes);
    }
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @param {() => Promise<unknown>} run
   * @returns {Promise<void>}
   */
  async #attempt(run) {
    try {
      await run();
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
