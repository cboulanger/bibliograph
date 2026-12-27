/* global qxl */
/**
 * Edits a note as Markdown. It is saved when the user leaves the text.
 *
 * Object IDs: `editor`, see {@link qxl.mdeditor.Editor}.
 *
 * @typedef {bibliograph.plugins.references.Child} Child
 */
@qx.decorator.Class()
class NoteEditor extends qx.ui.container.Composite {
  /** Icons of the buttons, by their IDs */
  static #ICONS = {
    bold: "type-bold",
    italic: "type-italic",
    strike: "type-strikethrough",
    heading: "type-h1",
    bullets: "list-ul",
    numbers: "list-ol",
    quote: "quote",
    code: "code",
    link: "link-45deg",
    preview: "eye"
  };

  /** @type {Child|null} */
  #child = null;

  /** @type {string} the note that the user has started from, as HTML */
  #from = "";

  /** @type {string} the same as Markdown, or what was saved last */
  #shown = "";

  /** Number of changes that are being saved */
  #saving = 0;

  constructor() {
    super(new qx.ui.layout.Grow());
    this.setFocusable(true);
    this.add(this.getQxObject("editor"));
  }

  /** @returns {qxl.mdeditor.Editor} */
  @qx.decorator.Object()
  editor() {
    const icons = Object.entries(NoteEditor.#ICONS).map(([id, icon]) => [id, `@BootstrapIcons/${icon}/16`]);
    const editor = new qxl.mdeditor.Editor(Object.fromEntries(icons));
    editor.addListener("changeValue", () => this.#save());
    return editor;
  }

  /**
   * Called for another note, and again when it has changed. What the user is just writing stays.
   *
   * @param {Child} child
   */
  showChild(child) {
    const isOther = child !== this.#child;
    if (isOther) {
      this.finish();
      this.#child = child;
      this.#saving = 0;
      this.getQxObject("editor").setValid(true);
      this.getQxObject("editor").setPreview(false);
    }
    const isWriting = this.#saving || this.getQxObject("editor").getValue() !== this.#shown;
    if (isOther || (!isWriting && child.getNote() !== this.#from)) {
      this.#fill();
    }
  }

  /** Saves what the user has not finished */
  finish() {
    this.#save();
  }

  /** @override */
  getFocusElement() {
    return this.getQxObject("editor").getFocusElement();
  }

  /** @override */
  focus() {
    this.getQxObject("editor").focus();
  }

  /** Shows the present version of the note */
  #fill() {
    this.#from = this.#child.getNote();
    this.#shown = qxl.mdeditor.Html.toMarkdown(this.#from);
    this.getQxObject("editor").setValue(this.#shown);
  }

  /**
   * @returns {Promise<void>}
   */
  async #save() {
    const child = this.#child;
    const editor = this.getQxObject("editor");
    const text = editor.getValue();
    if (!child || text === this.#shown) {
      return;
    }
    const [from, before] = [this.#from, this.#shown];
    const to = NoteEditor.toNote(text, from);
    this.#from = to;
    this.#shown = text;
    this.#saving++;
    editor.setValid(true);
    const saved = await child.saveNote(from, to);
    if (child !== this.#child || editor.isDisposed()) {
      return;
    }
    this.#saving--;
    if (!saved) {
      // The text stays, so that the user can try again
      this.#from = from;
      this.#shown = before;
      editor.setValid(false);
    } else if (!this.#saving && child.getNote() !== this.#from && editor.getValue() === this.#shown) {
      this.#fill(); // The user has chosen the version of somebody else
    }
  }

  /**
   * @param {string} text Markdown
   * @param {string} before the HTML of the note until now
   * @returns {string} HTML, in the element that Zotero puts around notes, if it was there before
   */
  static toNote(text, before) {
    const html = qxl.mdeditor.Html.fromMarkdown(text).trim();
    const version = /^<div data-schema-version="\d{1,4}">/.exec(before.slice(0, 40))?.[0];
    return version ? `${version}${html}</div>` : html;
  }
}
