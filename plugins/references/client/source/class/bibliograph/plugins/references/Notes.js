/**
 * The notes of an item, which can be edited as plain text, and a list of its attachments with links to their files. Changes of a note are saved when
 * the user leaves it.
 *
 * Object IDs, below `application/workspace/references/editor/about/notes`: `add`, and for each note, counted from 0, `note-<n>`
 * and `delete-<n>`; `attachment-<n>`; `attach`.
 *
 * @typedef {{key: string, version: number, type: string, fields: Record<string, string>}} Child
 */
@qx.decorator.Class({ name: "bibliograph.plugins.references.Notes", include: [qx.locale.MTranslation] })
class Notes extends qx.ui.container.Composite {
  /** @type {string|null} key of the item */
  #item = null;

  /** @type {Array<{draft: bibliograph.plugins.references.Draft, field: qx.ui.form.TextArea, shown: string, saving: number}>} */
  #notes = [];

  /** @type {string} what the present widgets were built for */
  #built = "";

  /** @type {string|null} key of a note that was just created */
  #next = null;

  /** Whether the program is filling in a note */
  #filling = false;

  /** @type {qx.ui.core.Widget[]} */
  #owned = [];

  #rows;
  #options;

  /**
   * @param {object} options all functions show errors themselves
   * @param {(child: Child) => bibliograph.plugins.references.Draft} options.createDraft
   * @param {(draft: bibliograph.plugins.references.Draft, parts: Record<string, {from: unknown, to: unknown}>) =>
   *   Promise<boolean>} options.save returns whether it was saved
   * @param {(parent: string) => Promise<string|null>} options.create adds an empty note and returns its key
   * @param {(note: Child, isEmpty: boolean) => Promise<void>} options.remove
   * @param {(parent: string) => Promise<void>} options.attach lets the user choose a file, and stores it
   * @param {(attachment: Child) => Promise<string>} options.getAddress address of the file of an attachment
   */
  constructor(options) {
    super(new qx.ui.layout.VBox(6));
    this.set({ padding: [0, 10, 10, 10] });
    this.#options = options;
    this.#rows = new qx.ui.container.Composite(new qx.ui.layout.VBox(6));
    this.add(this.#rows);
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    ["add", "attach"].forEach(id => buttons.add(this.getQxObject(id)));
    this.add(buttons);
    this.exclude();
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("add")
  addButton() {
    const button = new qx.ui.form.Button(this.tr("Add note")).set({ alignX: "left", allowGrowX: false });
    button.addListener("execute", async () => {
      const key = await this.#options.create(this.#item);
      if (key) {
        this.#next = key;
        this.#focusNext();
      }
    });
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("attach")
  attachButton() {
    const button = new qx.ui.form.Button(this.tr("Attach file …"));
    button.addListener("execute", async () => {
      button.setEnabled(false);
      await this.#options.attach(this.#item);
      button.setEnabled(true);
    });
    return button;
  }

  /**
   * Shows the children of an item. Notes that the user is just changing stay as they are.
   *
   * @param {string} item its key
   * @param {Child[]} children
   * @param {boolean} editable
   * @param {boolean} canAttach whether files can be added
   */
  show(item, children, editable, canAttach) {
    const { NoteText } = bibliograph.plugins.references;
    const built = JSON.stringify([item, editable, children.map(({ key, fields }) => [key, NoteText.isPlain(fields.note ?? "")]),
      children.filter(({ type }) => type !== "note")]);
    this.#item = item;
    if (built === this.#built) {
      const notes = children.filter(({ type }) => type === "note");
      this.#notes.forEach((entry, index) => {
        entry.draft.update(notes[index]);
        this.#refresh(entry);
      });
    } else {
      this.#build(children, editable);
      this.#built = built;
    }
    this.getQxObject("add").setVisibility(editable ? "visible" : "excluded");
    this.getQxObject("attach").setVisibility(editable && canAttach ? "visible" : "excluded");
    this.setVisibility(editable || children.length ? "visible" : "excluded");
    this.#focusNext();
  }

  /** Removes everything */
  clear() {
    this.#item = null;
    this.#built = "";
    this.#empty();
    this.exclude();
  }

  /**
   * @param {Child[]} children
   * @param {boolean} editable
   */
  #build(children, editable) {
    // Notes that stay keep their widgets, because the user may be writing in one
    const before = this.#notes;
    const kept = new Map(before.filter(({ field }) => editable && field.getEnabled()).map(entry => [entry.draft.item.key, entry]));
    const focused = before.find(({ field }) => field.hasState("focused"));
    kept.forEach(({ field }) => field.getLayoutParent().remove(field));
    this.#empty([...kept.values()].map(({ field }) => field));
    const notes = children.filter(({ type }) => type === "note");
    if (notes.length) {
      this.#rows.add(this.#title(this.tr("Notes")));
    }
    this.#notes = notes.map((note, index) => {
      const isPlain = bibliograph.plugins.references.NoteText.isPlain(note.fields.note ?? "");
      const entry = (isPlain && kept.get(note.key)) || this.#createNote(note, editable && isPlain);
      kept.delete(note.key);
      entry.draft.update(note);
      this.#refresh(entry);
      this.#own(entry.field, `note-${index}`);
      this.#rows.add(entry.field);
      if (!isPlain) {
        this.#rows.add(new qx.ui.basic.Label(this.tr("This note has a format that cannot be edited here.")).set({ textColor: "text-disabled" }));
      }
      if (editable) {
        const remove = new qx.ui.form.Button(this.tr("Delete note")).set({ alignX: "right", allowGrowX: false });
        remove.addListener("execute", () => this.#options.remove(entry.draft.item, !entry.field.getValue()?.trim()));
        this.#own(remove, `delete-${index}`);
        this.#rows.add(remove);
      }
      return entry;
    });
    kept.forEach(({ field }) => field.destroy());
    if (focused && !focused.field.isDisposed()) {
      focused.field.focus();
    }

    const others = children.filter(({ type }) => type !== "note");
    if (others.length) {
      this.#rows.add(this.#title(this.tr("Attachments")));
    }
    others.forEach((attachment, index) => {
      const { title, url = "", filename } = attachment.fields;
      const text = title || filename || url || "–";
      const label = new qx.ui.basic.Label().set({ rich: true });
      this.#own(label, `attachment-${index}`);
      this.#rows.add(label);
      // Other addresses could run a script
      Notes.#link(label, text, /^https?:\/\//i.test(url) ? url : null);
      if (filename) {
        this.#options.getAddress(attachment).then(address => label.isDisposed() || Notes.#link(label, text, address));
      }
    });
  }

  /**
   * @param {Child} note
   * @param {boolean} editable
   * @returns {{draft: bibliograph.plugins.references.Draft, field: qx.ui.form.TextArea, shown: string, saving: number}}
   */
  #createNote(note, editable) {
    const field = new qx.ui.form.TextArea().set({ minimalLineHeight: 3, autoSize: true, maxHeight: 300, enabled: editable });
    const entry = { draft: this.#options.createDraft(note), field, shown: "", saving: 0 };
    field.addListener("changeValue", () => this.#edited(entry));
    return entry;
  }

  /**
   * Shows the present text, unless the user is changing it
   *
   * @param {{draft: bibliograph.plugins.references.Draft, field: qx.ui.form.TextArea, shown: string, saving: number}} entry
   */
  #refresh(entry) {
    const value = (entry.field.getValue() ?? "").trim();
    if (!entry.saving && value === entry.shown) {
      entry.shown = bibliograph.plugins.references.NoteText.toText(entry.draft.item.fields.note ?? "");
      this.#filling = true;
      entry.field.setValue(entry.shown);
      this.#filling = false;
    }
  }

  /**
   * Saves a note
   *
   * @param {{draft: bibliograph.plugins.references.Draft, field: qx.ui.form.TextArea, shown: string, saving: number}} entry
   * @returns {Promise<void>}
   */
  async #edited(entry) {
    const text = (entry.field.getValue() ?? "").trim();
    if (this.#filling || text === entry.shown) {
      return;
    }
    const { NoteText } = bibliograph.plugins.references;
    const known = entry.draft.item.fields.note ?? "";
    // What the user has started from. If the note is different now, they have to choose
    const from = NoteText.toText(known) === entry.shown ? known : NoteText.toHtml(entry.shown);
    const before = entry.shown;
    entry.shown = text;
    entry.saving++;
    entry.field.setValid(true);
    const saved = await this.#options.save(entry.draft, { "field:note": { from, to: NoteText.toHtml(text) } });
    entry.saving--;
    if (entry.field.isDisposed()) {
      return;
    }
    if (saved) {
      this.#refresh(entry);
    } else {
      // The text stays, so that the user can try again
      entry.shown = before;
      entry.field.setValid(false);
    }
  }

  /** Lets the user write in a note that was just created, as soon as it is there */
  #focusNext() {
    const entry = this.#notes.find(({ draft }) => draft.item.key === this.#next);
    if (entry) {
      this.#next = null;
      if (entry.field.isSeeable()) {
        entry.field.focus();
      } else {
        entry.field.addListenerOnce("appear", () => entry.field.focus());
      }
    }
  }

  /**
   * @param {qx.ui.basic.Label} label
   * @param {string} text
   * @param {string|null} address without it, the label shows only the text
   */
  static #link(label, text, address) {
    const escaped = qx.bom.String.escape(text);
    const link = `<a href="${qx.bom.String.escape(address ?? "")}" target="_blank" rel="noopener noreferrer">${escaped}</a>`;
    label.setValue(address ? link : escaped);
  }

  /**
   * @param {string} text
   * @returns {qx.ui.basic.Label}
   */
  #title(text) {
    return new qx.ui.basic.Label(text).set({ font: "bold", paddingTop: 6 });
  }

  /**
   * @param {qx.ui.core.Widget} widget
   * @param {string} id
   */
  #own(widget, id) {
    this.addOwnedQxObject(widget, id);
    this.#owned.push(widget);
  }

  /**
   * @param {qx.ui.core.Widget[]} [kept] widgets that are used again
   */
  #empty(kept = []) {
    this.#owned.forEach(widget => this.removeOwnedQxObject(widget));
    this.#owned = [];
    this.#notes = [];
    this.#rows.removeAll().forEach(widget => kept.includes(widget) || widget.destroy());
  }
}
