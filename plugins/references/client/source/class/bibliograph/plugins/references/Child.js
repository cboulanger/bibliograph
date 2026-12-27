/**
 * A note or an attachment that is open in one or several places, for example beside the list and in a window of its own. All of
 * them share this object, so a change in one place appears in the others.
 *
 * Viewers receive it with `showChild(child)`, see `points.viewers` in {@link bibliograph.plugins.references.api}.
 *
 * @typedef {bibliograph.plugins.references.Draft.Item} Item
 * @typedef {{bytes: ArrayBuffer|null, version: string}} FileContent `bytes` is null if the file is larger than wanted
 */
@qx.decorator.Class({
  events: {
    /** Fired after there is a new version, or after the right to change it has changed */
    change: "qx.event.type.Event"
  }
})
class Child extends qx.core.Object {
  #draft;
  #library;
  #save;
  #getAddress;
  #readFile;
  #saveFile;
  #editable;
  #canSaveFile;

  /**
   * @param {object} options
   * @param {bibliograph.plugins.references.Draft} options.draft combines changes with those of others
   * @param {string} options.library ID of the library
   * @param {boolean} options.editable
   * @param {boolean} options.canSaveFile whether the user can change its file
   * @param {(draft: bibliograph.plugins.references.Draft, parts: Record<string, {from: unknown, to: unknown}>) =>
   *   Promise<boolean>} options.save shows errors itself, and returns whether it was saved
   * @param {(library: string, key: string) => Promise<string>} options.getAddress address of the file of an attachment
   * @param {(child: Child, maxSize: number, signal?: AbortSignal) => Promise<FileContent>} options.readFile see `readFile()`
   * @param {(child: Child, content: Blob, version: string) =>
   *   Promise<{version: string, isMine: boolean}|null>} options.saveFile shows errors itself, and returns null then
   */
  constructor({ draft, library, editable, canSaveFile, save, getAddress, readFile, saveFile }) {
    super();
    this.#draft = draft;
    this.#library = library;
    this.#editable = editable;
    this.#save = save;
    this.#getAddress = getAddress;
    this.#canSaveFile = canSaveFile;
    this.#readFile = readFile;
    this.#saveFile = saveFile;
  }

  /** @returns {Item} the latest version that is known */
  getItem() {
    return this.#draft.item;
  }

  /** @returns {string} */
  getKey() {
    return this.#draft.item.key;
  }

  /** @returns {string} ID of the library */
  getLibrary() {
    return this.#library;
  }

  /** @returns {"note"|"attachment"} */
  getKind() {
    return this.#draft.item.type === "note" ? "note" : "attachment";
  }

  /** @returns {boolean} whether the user can change it */
  isEditable() {
    return this.#editable;
  }

  /** @returns {boolean} whether the user can change the file of an attachment */
  canSaveFile() {
    return this.#canSaveFile && Boolean(this.getFileName());
  }

  /** @returns {string} the HTML of a note. It can come from anywhere, so never show it without cleaning it */
  getNote() {
    return this.#draft.item.fields.note ?? "";
  }

  /** @returns {string} name of the file of an attachment, or an empty text if the library has no file for it */
  getFileName() {
    return this.#draft.item.fields.filename ?? "";
  }

  /** @returns {string} the first line of a note, or the title of an attachment. It can be empty */
  getTitle() {
    const { title, filename, url } = this.#draft.item.fields;
    return this.getKind() === "note" ?
      bibliograph.plugins.references.NoteText.toText(this.getNote()).split("\n")[0] :
      title || filename || url || "";
  }

  /**
   * The address of the file, for a request with the session of the user
   *
   * @param {string} [key] another attachment in the same library, for example a picture in a note
   * @returns {Promise<string>}
   */
  getFileAddress(key = this.getKey()) {
    return this.#getAddress(this.#library, key);
  }

  /**
   * Where users can open an attachment: its file, or the page on the web that it links to
   *
   * @returns {Promise<string|null>} null if there is neither
   */
  async getAddress() {
    if (this.getFileName()) {
      return this.getFileAddress();
    }
    const { url = "" } = this.#draft.item.fields;
    // Other addresses could run a script
    return /^https?:\/\//i.test(url) ? url : null;
  }

  /**
   * Saves a note. If somebody else has changed it in the meantime, the user is asked which version to keep. Errors are shown.
   *
   * @param {string} from the HTML that the user has started from
   * @param {string} to the new HTML
   * @returns {Promise<boolean>} whether it was saved. If the user has chosen the other version, this is true too
   */
  async saveNote(from, to) {
    const saved = await this.#save(this.#draft, { "field:note": { from, to } });
    if (saved) {
      this.fireEvent("change");
    }
    return saved;
  }

  /**
   * Reads the file of an attachment. If its content changes, `change` is fired too
   *
   * @param {number} maxSize in bytes. Larger files are not loaded
   * @param {AbortSignal} [signal] ends the loading
   * @returns {Promise<FileContent>}
   * @throws {Error} with a message for the user
   */
  readFile(maxSize, signal) {
    return this.#readFile(this, maxSize, signal);
  }

  /**
   * Changes the content of the file. If somebody else has changed it in the meantime, the user is asked which version to keep.
   * Errors are shown.
   *
   * @param {Blob} content
   * @param {string} version from `readFile()`, or from the last call: what the user has started from
   * @returns {Promise<{version: string, isMine: boolean}|null>} the present version. `isMine` is false if the user has chosen that
   *   of somebody else. null if nothing was saved
   */
  saveFile(content, version) {
    return this.#saveFile(this, content, version);
  }

  /**
   * Accepts what was loaded, unless it is older than what is known
   *
   * @param {Item} item
   * @param {boolean} editable
   * @param {boolean} canSaveFile
   */
  update(item, editable, canSaveFile) {
    const { Draft } = bibliograph.plugins.references;
    const before = this.#draft.item;
    const isNew = this.#draft.update(item) && !Draft.equal(before, item);
    if (isNew || editable !== this.#editable || canSaveFile !== this.#canSaveFile) {
      this.#editable = editable;
      this.#canSaveFile = canSaveFile;
      this.fireEvent("change");
    }
  }
}
