/**
 * A list whose entries can be in groups. The header of a group shows and hides its entries.
 *
 * Object IDs: `group-<id>` for each header.
 *
 * @typedef {{id: string, label: string|qx.locale.LocalizedString}} Group
 * @typedef {{id: string, label: string, group?: string, isOff?: boolean}} Entry `isOff` shows it in grey
 */
@qx.decorator.Class()
class GroupedList extends qx.ui.form.List {
  /** Entries of a group start below the text of its header */
  static INDENT = 27;

  /** @type {Set<string>} IDs of the closed groups. They stay closed when the entries change */
  #closed = new Set();

  /** @type {Set<string>|null} IDs of the groups closed during a search, which begins with all groups open. Null without a search */
  #closedInSearch = null;

  /** @type {(entry: Entry) => boolean} */
  #filter = () => true;

  /** @type {Map<string, {header: qx.ui.form.Button, items: qx.ui.form.ListItem[]}>} the groups that have entries */
  #groups = new Map();

  /** @type {Map<qx.ui.form.ListItem, Entry>} */
  #entries = new Map();

  constructor() {
    super();
    this.addListener("changeSelection", () => this.#updateColors());
  }

  /** @returns {Function} class of the selection manager */
  get SELECTION_MANAGER() {
    return bibliograph.plugins.access_admin.GroupSelection;
  }

  /**
   * Replaces the content
   *
   * @param {Entry[]} entries those without a known group come first
   * @param {Group[]} groups in their order. Those without entries are left out
   */
  showEntries(entries, groups) {
    // The header with the focus is replaced by another one
    const focused = [...this.#groups].find(([, { header }]) => header.hasState("focused"))?.[0];
    this.#groups.forEach(({ header }) => this.removeOwnedQxObject(header));
    this.#groups.clear();
    this.#entries.clear();
    this.removeAll().forEach(child => child.destroy());

    const addItems = each =>
      each.map(entry => {
        const item = new qx.ui.form.ListItem(entry.label, null, entry.id);
        this.#entries.set(item, entry);
        this.add(item);
        return item;
      });
    addItems(entries.filter(({ group }) => !groups.some(({ id }) => id === group)));
    for (const { id, label } of groups) {
      const members = entries.filter(({ group }) => group === id);
      if (members.length) {
        const header = this.#createHeader(id, label);
        this.add(header);
        const items = addItems(members);
        items.forEach(item => item.setPaddingLeft(GroupedList.INDENT));
        this.#groups.set(id, { header, items });
      }
    }
    this.#updateAll();
    this.#updateColors();
    this.#groups.get(focused)?.header.focus();
  }

  /**
   * Shows only some of the entries, in open groups. Without a filter, the groups are open or closed as before.
   *
   * @param {((entry: Entry) => boolean)|null} filter
   */
  setFilter(filter) {
    this.#filter = filter ?? (() => true);
    this.#closedInSearch = filter && new Set();
    this.#updateAll();
  }

  /**
   * Opens the group of an entry
   *
   * @param {string} entryId
   */
  reveal(entryId) {
    for (const [id, { items }] of this.#groups) {
      if (items.some(item => item.getModel() === entryId)) {
        this.#closed.delete(id);
        this.#update(id);
      }
    }
  }

  /**
   * @param {string} id
   * @param {string|qx.locale.LocalizedString} label
   * @returns {qx.ui.form.Button}
   */
  #createHeader(id, label) {
    const header = new qx.ui.form.Button(label).set({ appearance: "toolbar-button", font: "bold", marginRight: 0 });
    header.addListener("execute", () => {
      const closed = this.#closedInSearch ?? this.#closed;
      if (!closed.delete(id)) {
        closed.add(id);
      }
      this.#update(id);
    });
    // The list would use these keys for its selection
    header.addListener("keypress", event => {
      if (["Enter", "Space"].includes(event.getKeyIdentifier())) {
        event.stopPropagation();
      }
    });
    this.addOwnedQxObject(header, `group-${id}`);
    return header;
  }

  /** The lighter grey is hard to read on the background of the selection */
  #updateColors() {
    for (const [item, { isOff }] of this.#entries) {
      if (isOff) {
        item.setTextColor(this.isSelected(item) ? "text-muted" : "text-disabled");
      }
    }
  }

  /** Shows and hides everything as the filter and the closed groups demand */
  #updateAll() {
    this.#entries.forEach((entry, item) => item.setVisibility(this.#filter(entry) ? "visible" : "excluded"));
    [...this.#groups.keys()].forEach(id => this.#update(id));
  }

  /** @param {string} id of a group whose state has changed */
  #update(id) {
    const { header, items } = this.#groups.get(id);
    const isOpen = !(this.#closedInSearch ?? this.#closed).has(id);
    const found = items.filter(item => this.#filter(this.#entries.get(item)));
    header.setVisibility(found.length ? "visible" : "excluded");
    header.setIcon(`@BootstrapIcons/chevron-${isOpen ? "down" : "right"}/12`);
    header.getContentElement().setAttribute("aria-expanded", String(isOpen));
    found.forEach(item => item.setVisibility(isOpen ? "visible" : "excluded"));
  }
}
