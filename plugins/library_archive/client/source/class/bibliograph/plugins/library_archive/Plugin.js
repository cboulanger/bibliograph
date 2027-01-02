/**
 * The client side: an entry of the menu "Library" that exports the open library, and one of the menu "Admin" that creates a
 * library from an archive. The windows belong to these entries: `progress`, and `dialog` for the new library.
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** Size of the parts in which an archive is sent. The server accepts a bit more */
  static PART_SIZE = 50_000_000;

  /** @type {Map<qx.ui.menu.Button, bibliograph.plugins.library_archive.ProgressWindow>} the last window of each entry */
  #progress = new Map();

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.libraryMenu)
  libraryButtons() {
    this.exportCommand = this.context.command({
      label: this.tr("Export library …"),
      icon: "@BootstrapIcons/box-arrow-up/16",
      right: "manage",
      execute: () => this.exportLibrary()
    });
    this.exportButton = new qx.ui.menu.Button(null, null, this.exportCommand);
    return [{ id: "library_archive", widget: this.exportButton, order: 30 }];
  }

  /**
   * @returns {Array<{id: string, section: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.adminMenu)
  adminButtons() {
    const command = this.context.command({
      label: this.tr("Library from an archive …"),
      icon: "@BootstrapIcons/box-arrow-in-down/16",
      admin: true,
      execute: () => this.chooseFile()
    });
    this.importButton = new qx.ui.menu.Button(null, null, command);
    return [{ id: "library_archive", section: "data", widget: this.importButton, order: 10 }];
  }

  /**
   * @param {{right: string|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.right)
  showButton({ right }) {
    this.exportButton.setVisibility(right === "manage" ? "visible" : "excluded");
  }

  /**
   * Exports the open library, and lets the browser save the file
   *
   * @returns {Promise<void>}
   */
  async exportLibrary() {
    const library = this.context.get(bibliograph.api.state.library);
    const { name } = this.context.get(bibliograph.api.state.libraries).find(({ id }) => id === library);
    const question = this.tr("Export “%1” with all items, notes and files? The file also contains the trash. Everybody who has it can read all of this.", name);
    if (!(await this.context.dialogs.confirm(question))) {
      return;
    }
    const result = await this.#withProgress(this.exportButton, this.tr("Export of “%1”", name), async progress => {
      progress.showStatus(this.tr("The library is being exported …"));
      const { job } = await this.context.request("start_export", { library });
      return this.context.waitForJob(job, ({ value }) => progress.showStatus(this.tr("The library is being exported …"), value));
    });
    const link = document.createElement("a");
    link.href = await this.context.address("download", { library, file: result.file });
    link.download = "";
    link.click();
    const lines = [];
    if (result.missing_plugins.length) {
      lines.push(this.tr("The archive does not contain what these plugins have stored in the library: %1", result.missing_plugins.join(", ")));
    }
    if (result.private) {
      lines.push(this.trn("%1 private relation was left out.", "%1 private relations were left out.", result.private, result.private));
    }
    if (result.missing_files.length) {
      const more = result.more_missing_files ? this.tr("… and %1 more", result.more_missing_files) : "";
      lines.push(this.tr("These files do not exist any more, so they are missing in the archive:"), ...result.missing_files, more);
    }
    if (lines.length) {
      await this.context.dialogs.alert(lines.filter(line => String(line)).join("\n"));
    }
  }

  /** Lets the user choose an archive, and imports it */
  chooseFile() {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".zip";
    input.addEventListener("change", async () => {
      const [file] = input.files;
      if (!file) {
        return;
      }
      try {
        await this.importLibrary(file);
      } catch (error) {
        if (!this.context.signal.aborted) {
          await this.context.dialogs.alert(error.message);
        }
      }
    });
    input.click();
  }

  /**
   * Creates a library from an archive
   *
   * @param {File} file
   * @returns {Promise<void>}
   */
  async importLibrary(file) {
    const { id: upload } = await this.context.request("start_upload");
    const archive = await this.#withProgress(this.importButton, this.tr("Library from an archive"), async progress => {
      for (let offset = 0; offset < file.size; offset += Plugin.PART_SIZE) {
        progress.showStatus(this.tr("The file is being uploaded …"), (offset / file.size) * 100);
        await this.context.request("upload_part", { upload, offset, body: file.slice(offset, offset + Plugin.PART_SIZE) });
      }
      return this.context.request("describe_upload", { upload });
    });
    const started = await this.#start(upload, archive);
    if (!started) {
      await this.context.request("delete_upload", { upload });
      return;
    }
    const { name, project, job } = started;
    const result = await this.#withProgress(this.importButton, this.tr("Library from an archive"), progress => {
      progress.showStatus(this.tr("The library is being created …"));
      return this.context.waitForJob(job, ({ value }) => progress.showStatus(this.tr("The library is being created …"), value));
    });
    const lines = [this.tr("The library “%1” was created. Items: %2", name, result.items)];
    if (!project) {
      lines.push(this.tr("It does not belong to a project yet, so nobody can open it. You can change this in the window “Users and projects”."));
    }
    if (result.adapted) {
      lines.push(this.tr("%1 items had fields that do not exist here. You find their content in the field “Extra”.", result.adapted));
    }
    if (result.missing_plugins.length) {
      lines.push(this.tr("The data of these plugins were left out, because they are not switched on: %1", result.missing_plugins.join(", ")));
    }
    await this.context.dialogs.alert(lines.join("\n\n"));
  }

  /**
   * Asks for name, ID and project until the server accepts them
   *
   * @param {string} upload
   * @param {{library_id: string, library_name: string, created: string, items: number, files: number,
   *   projects: Array<{id: string, name: string}>}} archive
   * @returns {Promise<{name: string, project: string, job: string}|null>} null if the user has cancelled
   */
  async #start(upload, archive) {
    let values = { name: archive.library_name, id: archive.library_id, project: "" };
    let problem = "";
    while (true) {
      const dialog = new bibliograph.plugins.library_archive.NewLibraryDialog(archive, problem);
      this.importButton.addOwnedQxObject(dialog, "dialog");
      values = await dialog.edit(values);
      if (!values) {
        return null;
      }
      const { name, id, project } = values;
      try {
        const { job } = await this.context.request("start_import", { upload, body: { name, id, project: project || null } });
        return { name, project, job };
      } catch (error) {
        if (this.context.signal.aborted) {
          throw error;
        }
        problem = error.message;
      }
    }
  }

  /**
   * Shows a window while something is done
   *
   * @template T
   * @param {qx.ui.menu.Button} button the entry that has started it
   * @param {string} caption
   * @param {(progress: bibliograph.plugins.library_archive.ProgressWindow) => Promise<T>} run
   * @returns {Promise<T>}
   */
  async #withProgress(button, caption, run) {
    const progress = new bibliograph.plugins.library_archive.ProgressWindow(caption);
    const previous = this.#progress.get(button);
    if (previous && !previous.isDisposed()) {
      // It is disposed only after the present event, so it still has the ID
      button.removeOwnedQxObject(previous);
      previous.finish();
    }
    this.#progress.set(button, progress);
    button.addOwnedQxObject(progress, "progress");
    progress.edit();
    try {
      return await run(progress);
    } finally {
      progress.finish();
    }
  }
}
