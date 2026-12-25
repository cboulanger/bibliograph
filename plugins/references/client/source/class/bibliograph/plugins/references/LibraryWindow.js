/**
 * The list of libraries. The event `openLibrary` has the ID of the one that the user has chosen with a click or the Enter key.
 *
 * Object ID: `list`.
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.references.LibraryWindow",
  events: { openLibrary: "qx.event.type.Data" },
  include: [qx.locale.MTranslation]
})
class LibraryWindow extends qx.ui.window.DetachableWindow {
  constructor() {
    super();
    this.set({
      caption: this.tr("Libraries"),
      layout: new qx.ui.layout.Grow(),
      width: 300,
      height: 350,
      showMinimize: false,
      showMaximize: false,
      contentPadding: 0
    });
    this.add(this.getQxObject("list"));
    this.addListener("appear", () => {
      this.center();
      this.getQxObject("list").focus();
    });
  }

  /** @returns {qx.ui.form.List} */
  @qx.decorator.Object()
  list() {
    const list = new qx.ui.form.List().set({ selectionMode: "single", decorator: null });
    // The arrow keys only move the selection
    list.addListener("tap", () => this.#choose());
    list.addListener("keypress", event => event.getKeyIdentifier() === "Enter" && this.#choose());
    return list;
  }

  /**
   * @param {Array<{id: string, name: string}>} libraries
   * @param {string|null} open ID of the open one
   */
  showLibraries(libraries, open) {
    const list = this.getQxObject("list");
    list.removeAll().forEach(item => item.destroy());
    libraries.forEach(({ id, name }) => list.add(new qx.ui.form.ListItem(name, null, id)));
    if (open) {
      list.setModelSelection([open]);
    }
  }

  /** Announces the selected library */
  #choose() {
    const [selected] = this.getQxObject("list").getSelection();
    if (selected) {
      this.close();
      this.fireDataEvent("openLibrary", selected.getModel());
    }
  }
}
