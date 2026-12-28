/**
 * The client side of the sample plugin: a page with the notes of the open library, and a button to add one.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.sample.api.state;

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.toolbar)
  buttons() {
    const add = this.context.command({ label: this.tr("Add note"), right: "edit", execute: () => this.askForNote() });
    const sign = this.context.command({ label: this.tr("Sign"), execute: () => this.showSignature() });
    return [
      { id: "sample-add", widget: new qx.ui.toolbar.Button(null, null, add), section: "add" },
      { id: "sample-sign", widget: new qx.ui.toolbar.Button(null, null, sign), section: "more" }
    ];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.tabview.Page}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.workspace)
  pages() {
    const page = new qx.ui.tabview.Page(this.tr("Notes"));
    page.setLayout(new qx.ui.layout.Grow());
    const list = new qx.ui.form.List();
    page.addOwnedQxObject(list, "list");
    page.add(list);
    this.page = page;
    this.list = list;
    return [{ id: "sample", widget: page }];
  }

  /**
   * Loads the notes whenever another library is opened or the notes have changed
   *
   * @param {{library: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{id: number, author: string, text: string}>>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.sample.api.state.notes, [
    bibliograph.api.state.library,
    bibliograph.plugins.sample.api.state.revision
  ])
  loadNotes({ library }, { signal }) {
    return library ? this.context.request("list_notes", { library }, { signal }) : [];
  }

  /**
   * @param {{notes: Array<{author: string, text: string}>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.sample.api.state.notes)
  showNotes({ notes }) {
    this.list.removeAll().forEach(item => item.destroy());
    notes.forEach(({ author, text }) => this.list.add(new qx.ui.form.ListItem(`${text} (${author})`)));
  }

  /**
   * @param {string} text
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.sample.api.actions.addNote)
  async addNote(text) {
    await this.context.request("add_note", { library: this.context.get(bibliograph.api.state.library), body: { text } });
  }

  /**
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.sample.api.actions.reload)
  reload({ set }) {
    set({ revision: this.context.get(bibliograph.plugins.sample.api.state.revision) + 1 });
  }

  /**
   * The server announces new notes to everybody who can see the library, including the author
   *
   * @param {{library: string}} event
   */
  @bibliograph.annotation.on(bibliograph.plugins.sample.api.events.noteAdded)
  async noticeNote({ library }) {
    if (library === this.context.get(bibliograph.api.state.library)) {
      await this.context.call(bibliograph.plugins.sample.api.actions.reload);
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async askForNote() {
    const dialog = new bibliograph.plugins.sample.NoteDialog();
    this.page.addOwnedQxObject(dialog, "note");
    const values = await dialog.edit();
    if (values) {
      await this.context.call(bibliograph.plugins.sample.api.actions.addNote, values.text);
    }
  }

  /**
   * Needs a secret, for which the client asks if it is missing
   *
   * @returns {Promise<void>}
   */
  async showSignature() {
    await this.context.dialogs.alert(await this.context.request("sign", { text: "sample" }));
  }
}
