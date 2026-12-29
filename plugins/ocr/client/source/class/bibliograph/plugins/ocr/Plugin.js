/**
 * The client side: recognizes the text of attached PDFs.
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.ocr.api.state;

  /** @type {bibliograph.plugins.references.Child|null} the selected attachment */
  #child = null;

  /** ID of the job that the user has cancelled */
  #cancelled = "";

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number, show: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.attachmentButtons)
  buttons() {
    this.button = new bibliograph.plugins.ocr.RecognizeButton();
    this.button.addListener("recognize", () => this.#attempt(() => this.recognizeSelected()));
    this.button.addListener("cancel", () => this.#attempt(() => this.context.call(bibliograph.plugins.ocr.api.actions.cancel)));
    const show = child => {
      this.#child = child;
      this.#update();
    };
    return [{ id: "ocr", widget: this.button, order: 0, show }];
  }

  /**
   * @param {{running: {name: string, done: number, total: number}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.ocr.api.state.running)
  showRunning({ running }) {
    this.button.showRunning(running);
    this.#update();
  }

  /** The button is only there for PDFs that the user can change, the progress always */
  #update() {
    const isOffered = this.#child?.canSaveFile() && this.#child.getFileName().toLowerCase().endsWith(".pdf");
    const isRunning = this.context.get(bibliograph.plugins.ocr.api.state.running);
    this.button.setVisibility(isOffered || isRunning ? "visible" : "excluded");
  }

  // Actions

  /**
   * @param {{library: string, attachment: string, name: string, languages: string[], rebuild: boolean, keep_old: boolean}} wanted
   * @param {{set: Function}} helpers
   * @returns {Promise<{outcome: "replaced"|"added"|"unchanged", attachment: string}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.ocr.api.actions.recognize)
  async recognize({ library, attachment, name, languages, rebuild, keep_old }, { set }) {
    const running = { library, attachment, name, job: "", done: 0, total: 0 };
    set({ running });
    try {
      const body = { languages, rebuild, keep_old };
      const { job } = await this.context.request("recognize", { library, key: attachment, body });
      set({ running: { ...running, job } });
      return await this.context.waitForJob(job, ({ done, total }) =>
        set({ running: { ...running, job, done: done ?? 0, total: total ?? 0 } })
      );
    } finally {
      if (!this.context.signal.aborted) {
        set({ running: null });
      }
    }
  }

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.ocr.api.actions.cancel)
  async cancel() {
    const job = this.context.get(bibliograph.plugins.ocr.api.state.running)?.job;
    if (job) {
      this.#cancelled = job;
      await this.context.request("core.cancel_job", { job_id: job });
    }
  }

  /**
   * Another plugin needs the text of a PDF
   *
   * @param {{key: string, reason: string}} wanted
   * @returns {Promise<string|null>} key of the attachment with the text, or null if there is none
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.recognizeText)
  async recognizeFor({ key, reason }) {
    const result = await this.#attempt(() => this.#ask(key, "", reason));
    return result?.attachment ?? null;
  }

  /**
   * Recognizes the text of the selected attachment, and tells about the result
   *
   * @returns {Promise<void>}
   */
  async recognizeSelected() {
    const name = this.#child.getFileName();
    const result = await this.#ask(this.#child.getKey(), name);
    if (result) {
      const texts = {
        replaced: this.tr("The text of “%1” was recognized.", name),
        added: this.tr("Somebody else has changed “%1” in the meantime. The file with the recognized text is a further attachment.", name),
        unchanged: this.tr("“%1” has a text already. If it is wrong, choose to replace it.", name)
      };
      await this.context.dialogs.alert(texts[result.outcome], this.tr("Recognize text").toString());
    }
  }

  // Helpers

  /**
   * Asks how to recognize the text, and does it
   *
   * @param {string} attachment key
   * @param {string} name name of the file
   * @param {string} [reason] why the text is needed
   * @returns {Promise<{outcome: string, attachment: string}|null>} null if the user does not want it
   */
  async #ask(attachment, name, reason = "") {
    const { state, actions } = bibliograph.plugins.ocr.api;
    if (this.context.get(state.running)) {
      throw new Error(this.tr("The text of another PDF is being recognized. Please wait until it is ready."));
    }
    const library = this.context.get(bibliograph.api.state.library);
    const { languages, selected } = await this.context.request("list_languages", { library, key: attachment });
    const dialog = new bibliograph.plugins.ocr.RecognizeDialog(languages, reason);
    this.button.addOwnedQxObject(dialog, "dialog");
    this.context.dialogs.place(dialog.getWidget()); // The list of attachments can be in a browser window
    const values = await dialog.edit({ languages: selected, rebuild: false, keep_old: false });
    return values && this.context.call(actions.recognize, { library, attachment, name, ...values });
  }

  /**
   * Runs something that the user has started, and shows errors, except that the user has stopped it
   *
   * @template T
   * @param {() => Promise<T>} run
   * @returns {Promise<T|null>}
   */
  async #attempt(run) {
    try {
      return await run();
    } catch (error) {
      if (this.#cancelled) {
        this.#cancelled = "";
      } else if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
      return null;
    }
  }
}
