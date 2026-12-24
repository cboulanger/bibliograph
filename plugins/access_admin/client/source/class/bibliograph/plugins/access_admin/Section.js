/**
 * A page of the window: a list of entries, and the fields of the selected one.
 *
 * @typedef {{id: string, label: string}} Entry
 */
@qx.decorator.Class({ name: "bibliograph.plugins.access_admin.Section" })
class Section extends qx.ui.tabview.Page {
  #build;

  /** @type {Entry[]} */
  #entries = [];

  /** @type {string} what the fields were built for */
  #built = "";

  /** @type {string|null} an entry to select when it appears */
  #wanted = null;

  /**
   * @param {string} label
   * @param {(details: bibliograph.plugins.access_admin.Details, entry: Entry) => void} build creates the fields of an entry
   */
  constructor(label, build) {
    super(label);
    this.#build = build;
    this.setLayout(new qx.ui.layout.HBox(10));
    const left = new qx.ui.container.Composite(new qx.ui.layout.VBox(5));
    left.add(this.getQxObject("list"), { flex: 1 });
    left.add(this.getQxObject("add"));
    this.add(left);
    this.add(new qx.ui.container.Scroll(this.getQxObject("details")), { flex: 1 });
    this.getQxObject("list").addListener("changeSelection", () => this.#show());
  }

  /** @returns {qx.ui.form.List} */
  @qx.decorator.Object()
  list() {
    return new qx.ui.form.List().set({ width: 200, selectionMode: "single" });
  }

  /** @returns {qx.ui.form.Button} the owner of the page adds what it does */
  @qx.decorator.Object("add")
  addButton() {
    return new qx.ui.form.Button(this.tr("New …"));
  }

  /** @returns {bibliograph.plugins.access_admin.Details} */
  @qx.decorator.Object()
  details() {
    return new bibliograph.plugins.access_admin.Details();
  }

  /**
   * Shows entries. The selected one stays selected.
   *
   * @param {Entry[]} entries
   */
  showEntries(entries) {
    const list = this.getQxObject("list");
    const selected = this.#wanted ?? list.getSelection()[0]?.getModel();
    this.#entries = entries;
    list.removeAll().forEach(item => item.destroy());
    entries.forEach(({ id, label }) => list.add(new qx.ui.form.ListItem(label, null, id)));
    if (entries.some(({ id }) => id === selected)) {
      list.setModelSelection([selected]);
      this.#wanted = null;
    }
    this.#show();
  }

  /**
   * Selects an entry, also one that is not there yet
   *
   * @param {string} id
   */
  select(id) {
    this.#wanted = id;
    this.showEntries(this.#entries);
  }

  /** Shows again what is stored, for example after a change was refused */
  rebuild() {
    this.#built = "";
    this.#show();
  }

  /** Shows the fields of the selected entry. If nothing has changed, what the user is entering stays */
  #show() {
    const id = this.getQxObject("list").getSelection()[0]?.getModel();
    const entry = this.#entries.find(each => each.id === id);
    const state = JSON.stringify(entry ?? null);
    if (state !== this.#built) {
      this.#built = state;
      const details = this.getQxObject("details");
      details.clear();
      if (entry) {
        this.#build(details, entry);
      }
    }
  }
}
