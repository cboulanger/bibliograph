/* global AbortController, Blob */
/**
 * Shows a text file, and lets the user change it. It is saved when the user leaves the text, or with Ctrl (Mac: Cmd) and S.
 *
 * Object IDs: `message`, `text`.
 *
 * @ignore(AbortController)
 * @ignore(Blob)
 *
 * @typedef {bibliograph.plugins.references.Child} Child
 * @typedef {bibliograph.plugins.text_editor.TextFile.Format} Format
 * @typedef {{child: Child, version: string, format: Format|null, saved: string, wanted: string, isSaving: boolean,
 *   isOutdated: boolean}} OpenFile `version` is that of the file, `saved` its text, and `wanted` the text that is being saved.
 *   `isOutdated`: there may be a newer version, which was not shown because the user had changed the text
 */
@qx.decorator.Class({ include: [qx.locale.MTranslation] })
class TextView extends qx.ui.container.Composite {
  /** Larger files make browsers slow */
  static #MAX_SIZE = 5_000_000;

  /** @type {Child|null} */
  #child = null;

  /** Version of the attachment for which the file was loaded last */
  #loadedFor = 0;

  /** @type {AbortController|null} ends the loading */
  #loading = null;

  /** @type {OpenFile|null} null until it is loaded */
  #file = null;

  /** Whether the text gets the focus as soon as it is there */
  #isFocusWanted = false;

  constructor() {
    super(new qx.ui.layout.VBox());
    this.setFocusable(true);
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("text"), { flex: 1 });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, padding: 10, textColor: "text-muted", visibility: "excluded" });
  }

  /** @returns {qx.ui.form.TextArea} */
  @qx.decorator.Object()
  text() {
    const text = new qx.ui.form.TextArea().set({ minHeight: 60, font: "monospace", visibility: "excluded" });
    text.addListener("changeValue", () => this.#save());
    text.addListener("keydown", event => {
      if (event.getKeyIdentifier() === "S" && event.isCtrlOrCommandPressed() && !event.isShiftPressed() && !event.isAltPressed()) {
        event.preventDefault();
        this.#save();
      }
    });
    return text;
  }

  /**
   * Called for another file, and again when the attachment has changed. What the user is just writing stays.
   *
   * @param {Child} child
   */
  showChild(child) {
    if (child !== this.#child) {
      this.finish();
      this.#child = child;
      this.#file = null;
      this.#loadedFor = 0;
      this.#isFocusWanted = false;
      this.getQxObject("text").set({ visibility: "excluded", valid: true });
      this.#showMessage(this.tr("The file is being loaded …"));
    }
    const { version } = child.getItem();
    if (version !== this.#loadedFor) {
      this.#loadedFor = version;
      this.#load();
    }
    this.#showRights();
  }

  /** Saves what the user has not finished */
  finish() {
    this.#save();
  }

  /** @override */
  getFocusElement() {
    return this.getQxObject("text").getFocusElement();
  }

  /** @override */
  focus() {
    if (this.#file) {
      this.getQxObject("text").focus();
    } else {
      this.#isFocusWanted = true;
    }
  }

  /**
   * Loads the file, and shows it unless the user has changed the text
   *
   * @returns {Promise<void>}
   */
  async #load() {
    this.#loading?.abort();
    const { signal } = (this.#loading = new AbortController());
    const child = this.#child;
    let loaded;
    try {
      loaded = await child.readFile(TextView.#MAX_SIZE, signal);
    } catch (error) {
      if (!signal.aborted && !this.#file) {
        this.#showMessage(this.tr("The file cannot be shown: %1", error.message), true);
      }
      return;
    }
    if (signal.aborted || this.isDisposed()) {
      return;
    }
    const { bytes, version } = loaded;
    const file = this.#file;
    if (file?.version === version) {
      return;
    }
    if (file && (file.isSaving || this.#isChanged())) {
      file.isOutdated = true; // If it is really another file, the user is asked when the text is saved
      return;
    }
    const content = bytes && bibliograph.plugins.text_editor.TextFile.decode(bytes);
    const text = this.getQxObject("text");
    if (!content) {
      this.#file = null;
      text.exclude();
      this.#showMessage(bytes ? this.tr("This is no text file. Use the link above to open it.") : this.tr("This file is too large to be shown here. Use the link above to open it."));
      return;
    }
    this.#file = { child, version, format: content.format, saved: content.text, wanted: content.text, isSaving: false, isOutdated: false };
    text.set({ value: content.text, valid: true, visibility: "visible" });
    this.#showMessage(content.format ? "" : this.tr("This file does not have the character encoding UTF-8, so it can only be read here."));
    this.#showRights();
    if (this.#isFocusWanted) {
      this.#isFocusWanted = false;
      text.isSeeable() ? text.focus() : text.addListenerOnce("appear", () => text.focus());
    }
  }

  /** @returns {boolean} whether the text differs from what was saved, or is being saved */
  #isChanged() {
    return this.#getText() !== this.#file.wanted;
  }

  /** @returns {string} what the user sees */
  #getText() {
    return this.getQxObject("text").getValue() ?? "";
  }

  /** Lets the user write only if it can be saved */
  #showRights() {
    this.getQxObject("text").setReadOnly(!(this.#file?.format && this.#child.canSaveFile()));
  }

  /**
   * @returns {Promise<void>}
   */
  async #save() {
    const file = this.#file;
    if (!file?.format || !this.#isChanged()) {
      return;
    }
    file.wanted = this.#getText();
    if (file.isSaving) {
      return; // The loop below goes on with it
    }
    const isShown = () => file === this.#file && !this.isDisposed();
    this.getQxObject("text").setValid(true);
    file.isSaving = true;
    while (file.wanted !== file.saved) {
      const text = file.wanted;
      const content = new Blob([bibliograph.plugins.text_editor.TextFile.encode(text, file.format)], { type: "text/plain" });
      const result = await file.child.saveFile(content, file.version);
      if (!result) {
        // The text stays, so that the user can try again
        file.wanted = file.saved;
        if (isShown()) {
          this.getQxObject("text").setValid(false);
        }
        break;
      }
      file.version = result.version;
      if (!result.isMine) {
        // The user has chosen the version of somebody else
        file.version = "";
        file.isOutdated = true;
        file.wanted = isShown() ? this.#getText() : file.saved;
        break;
      }
      file.saved = text;
    }
    file.isSaving = false;
    if (file.isOutdated && isShown()) {
      file.isOutdated = false;
      this.#load();
    }
  }

  /**
   * @param {string} text plain text
   * @param {boolean} [isError]
   */
  #showMessage(text, isError = false) {
    this.getQxObject("message").set({
      value: qx.bom.String.escape(String(text)),
      visibility: text ? "visible" : "excluded",
      textColor: isError ? "invalid" : "text-muted"
    });
  }

  /** @override */
  destruct() {
    this.#loading?.abort();
  }
}
