/**
 * A list whose entries can be in groups. The header of a group shows and hides its entries.
 *
 * Object IDs: `group-<id>` for each header.
 *
 * @typedef {{id: string, label: string|qx.locale.LocalizedString}} Group
 */
@qx.decorator.Class({ name: "bibliograph.plugins.access_admin.GroupedList" })
class GroupedList extends qx.ui.form.List {
  /** Entries of a group start below the text of its header */
  static INDENT = 27;

  /** @type {Set<string>} IDs of the closed groups. They stay closed when the entries change */
  #closed = new Set();

  /** @type {Map<string, {header: qx.ui.form.Button, items: qx.ui.form.ListItem[]}>} the groups that have entries */
  #groups = new Map();

  /** @returns {Function} class of the selection manager */
  get SELECTION_MANAGER() {
    return bibliograph.plugins.access_admin.GroupSelection;
  }

  /**
   * Replaces the content
   *
   * @param {Array<{id: string, label: string, group?: string}>} entries those without a known group come first
   * @param {Group[]} groups in their order. Those without entries are left out
   */
  showEntries(entries, groups) {
    // The header with the focus is replaced by another one
    const focused = [...this.#groups].find(([, { header }]) => header.hasState("focused"))?.[0];
    this.#groups.forEach(({ header }) => this.removeOwnedQxObject(header));
    this.#groups.clear();
    this.removeAll().forEach(child => child.destroy());

    const addItems = each =>
      each.map(({ id, label }) => {
        const item = new qx.ui.form.ListItem(label, null, id);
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
        this.#update(id);
      }
    }
    this.#groups.get(focused)?.header.focus();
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
      if (!this.#closed.delete(id)) {
        this.#closed.add(id);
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

  /** @param {string} id of a group whose state has changed */
  #update(id) {
    const { header, items } = this.#groups.get(id);
    const isOpen = !this.#closed.has(id);
    header.setIcon(`@BootstrapIcons/chevron-${isOpen ? "down" : "right"}/12`);
    header.getContentElement().setAttribute("aria-expanded", String(isOpen));
    items.forEach(item => item.setVisibility(isOpen ? "visible" : "excluded"));
  }
}
