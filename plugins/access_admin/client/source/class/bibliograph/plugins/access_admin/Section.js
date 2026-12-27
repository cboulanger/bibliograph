/**
 * A page of the window: a list of entries, and the fields of the selected one.
 *
 * @typedef {{id: string, label: string, group?: string, isOff?: boolean, description?: string}} Entry `group` is the ID of
 *   one of the groups of the section, and `isOff` shows the entry in grey
 */
@qx.decorator.Class()
class Section extends qx.ui.tabview.Page {
  #build;

  /** @type {Entry[]} */
  #entries = [];

  /** @type {string} what the fields were built for */
  #built = "";

  /** @type {string|null} ID of the entry whose fields are shown */
  #shown = null;

  /** @type {number} how many changes are being loaded that the fields of the entry show already, see {@link #keepDetails} */
  #keeping = 0;

  /** @type {string} the types in the menu of the button "New" */
  #types = "";

  /** @type {boolean} whether the list is being filled, so that its selection means nothing */
  #isFilling = false;

  /** @type {bibliograph.plugins.access_admin.GroupedList.Group[]} */
  #groups;

  /** @type {qx.ui.core.Widget|null} */
  #pane;

  /** @type {string|null} an entry to select when it appears */
  #wanted = null;

  /**
   * @param {string} label
   * @param {(details: qx.ui.core.Widget, entry: Entry) => void} build creates the fields of an entry
   * @param {object} [options]
   * @param {bibliograph.plugins.access_admin.GroupedList.Group[]} [options.groups] of the entries, in the order of the list
   * @param {qx.ui.core.Widget & {clear: () => void}} [options.pane] shows the selected entry instead of
   *   {@link bibliograph.plugins.access_admin.Details}. It scrolls itself, and `build` replaces what it shows. `clear()` is
   *   called when nothing is selected
   */
  constructor(label, build, { groups = [], pane = null } = {}) {
    super(label);
    this.#pane = pane;
    this.#groups = groups;
    this.#build = build;
    this.setLayout(new qx.ui.layout.HBox(10));
    const left = new qx.ui.container.Composite(new qx.ui.layout.VBox(5));
    left.add(this.getQxObject("search"));
    left.add(this.getQxObject("list"), { flex: 1 });
    left.add(this.getQxObject("add"));
    left.add(this.getQxObject("add-menu"));
    this.add(left);
    const details = this.getQxObject("details");
    this.add(pane ? details : new qx.ui.container.Scroll(details), { flex: 1 });
    this.getQxObject("list").addListener("changeSelection", () => this.#show());
  }

  /** @returns {qx.ui.form.TextField} filters the list while the user types. Hidden, unless the owner of the page shows it */
  @qx.decorator.Object()
  search() {
    const field = new qx.ui.form.TextField().set({ liveUpdate: true, placeholder: this.tr("Search"), visibility: "excluded" });
    field.addListener("changeValue", event => this.#search(event.getData() ?? ""));
    field.addListener("keypress", event => event.getKeyIdentifier() === "Escape" && field.setValue(""));
    return field;
  }

  /** @returns {bibliograph.plugins.access_admin.GroupedList} */
  @qx.decorator.Object()
  list() {
    return new bibliograph.plugins.access_admin.GroupedList().set({ width: 200, selectionMode: "single" });
  }

  /** @returns {qx.ui.form.Button} the owner of the page adds what it does */
  @qx.decorator.Object("add")
  addButton() {
    return new qx.ui.form.Button(this.tr("New …"));
  }

  /** @returns {qx.ui.form.MenuButton} replaces the button `add` if there are several types, see {@link #offerTypes} */
  @qx.decorator.Object("add-menu")
  addMenuButton() {
    return new qx.ui.form.MenuButton(this.tr("New")).set({ visibility: "excluded" });
  }

  /** @returns {qx.ui.core.Widget} {@link bibliograph.plugins.access_admin.Details}, or the pane given to the constructor */
  @qx.decorator.Object()
  details() {
    return this.#pane ?? new bibliograph.plugins.access_admin.Details();
  }

  /**
   * Lets the user choose the type of a new entry in a menu. With less than two types, there is the button without a menu.
   *
   * @param {Entry[]} types their IDs are the object IDs of the menu entries, below `add-menu`
   * @param {(type: string) => void} add creates an entry of a type, given by its ID
   */
  offerTypes(types, add) {
    const state = JSON.stringify(types);
    if (state === this.#types) {
      return; // The menu can be open
    }
    this.#types = state;
    const button = this.getQxObject("add-menu");
    button.getOwnedQxObjects().forEach(entry => button.removeOwnedQxObject(entry));
    button.getMenu()?.destroy();
    const menu = new qx.ui.menu.Menu();
    types.forEach(({ id, label }) => {
      const entry = new qx.ui.menu.Button(label);
      entry.addListener("execute", () => add(id));
      menu.add(entry);
      button.addOwnedQxObject(entry, id);
    });
    button.setMenu(menu);
    const hasChoice = types.length > 1;
    button.setVisibility(hasChoice ? "visible" : "excluded");
    this.getQxObject("add").setVisibility(hasChoice ? "excluded" : "visible");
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
    this.#isFilling = true;
    list.showEntries(entries, this.#groups);
    if (entries.some(({ id }) => id === selected)) {
      if (this.#wanted) {
        list.reveal(selected);
      }
      list.setModelSelection([selected]);
      this.#wanted = null;
    }
    this.#isFilling = false;
    this.#show();
  }

  /**
   * Selects an entry, also one that is not there yet
   *
   * @param {string} id
   */
  select(id) {
    this.#wanted = id;
    this.getQxObject("search").setValue("");
    this.showEntries(this.#entries);
  }

  /**
   * Loads something without creating the fields of the selected entry again. Use it if they already show what was changed, so
   * that the focus and what the user is doing there stay.
   *
   * @param {() => Promise<void>} load
   * @returns {Promise<void>}
   */
  async keepDetails(load) {
    this.#keeping++;
    try {
      await load();
    } finally {
      this.#keeping--;
    }
  }

  /** Shows again what is stored, for example after a change was refused */
  rebuild() {
    this.#built = "";
    this.#show();
  }

  /**
   * Shows only the entries that have all words in their label or description, in any order. The selected entry stays selected
   *
   * @param {string} text
   */
  #search(text) {
    const words = text.toLowerCase().split(/\s+/).filter(Boolean);
    const isFound = ({ label, description = "" }) => {
      const content = `${label} ${description}`.toLowerCase();
      return words.every(word => content.includes(word));
    };
    this.getQxObject("list").setFilter(words.length ? isFound : null);
  }

  /** Shows the fields of the selected entry. If nothing has changed, what the user is entering stays */
  #show() {
    if (this.#isFilling) {
      return;
    }
    const id = this.getQxObject("list").getSelection()[0]?.getModel();
    const entry = this.#entries.find(each => each.id === id);
    const state = JSON.stringify(entry ?? null);
    if (state !== this.#built) {
      this.#built = state;
      if (this.#keeping && entry && entry.id === this.#shown) {
        return;
      }
      this.#shown = entry?.id ?? null;
      const details = this.getQxObject("details");
      if (!entry || !this.#pane) {
        details.clear();
      }
      if (entry) {
        this.#build(details, entry);
      }
    }
  }
}
