/**
 * The folders as a tree below "All items", with the numbers of their items, followed by entries of other plugins. Items and
 * folders can be dropped on a folder. The event `select` has the query of what the user has chosen.
 *
 * Changes of other users replace the nodes. While a mouse button is pressed, they wait, because a drag needs its nodes.
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.folders.Tree",
  events: { select: "qx.event.type.Data", dropItems: "qx.event.type.Data", dropFolder: "qx.event.type.Data" }
})
class Tree extends qx.ui.tree.Tree {
  /** @type {Map<string|null, qx.ui.tree.core.AbstractTreeItem>} by the key of the folder or entry, null for all items */
  #nodes = new Map();

  /** @type {Map<string|null, qx.ui.basic.Label>} the numbers beside the nodes */
  #numbers = new Map();

  /** @type {Map<string|null, number>} the numbers of items */
  #counts = new Map();

  /** @type {bibliograph.plugins.folders.api.Entry[]} */
  #entries = [];

  /** Whether the program changes the selection */
  #adapting = false;

  /** @type {string} */
  #shown = "";

  /** Whether a mouse button or finger is down, so that a drag can be running */
  #pressed = false;

  /** @type {Parameters<Tree["showContent"]>|null} what to show after that */
  #waiting = null;

  /** @type {string[]} */
  #listeners = [];

  constructor() {
    super();
    this.set({ decorator: null, selectionMode: "single", openMode: "none" });
    this.addListener("changeSelection", event => {
      const node = event.getData()[0];
      if (!this.#adapting && node) {
        const key = node.getModel();
        this.fireDataEvent("select", this.#entries.find(({ id }) => id === key)?.query ?? (key === null ? {} : { folder: key }));
      }
    });
    const root = qx.core.Init.getApplication().getRoot();
    this.#listeners = [
      root.addListener("pointerdown", () => (this.#pressed = true), this, true),
      // The drop comes after these events
      ...["pointerup", "pointercancel"].map(type => root.addListener(type, () => window.setTimeout(() => this.#release()), this, true))
    ];
  }

  /**
   * Removes the listeners of the whole application
   */
  destruct() {
    this.#waiting = null;
    const root = qx.core.Init.getApplication().getRoot();
    this.#listeners.forEach(id => root.removeListenerById(id));
  }

  /**
   * Shows what has waited for the end of a drag
   */
  #release() {
    this.#pressed = false;
    if (this.#waiting) {
      this.showContent(...this.#waiting);
    }
  }

  /**
   * Shows folders and entries. Folders that were open stay open.
   *
   * @param {Array<{key: string, name: string, parent: string|null}>} folders sorted by name
   * @param {bibliograph.plugins.folders.api.Entry[]} entries of other plugins
   * @param {Record<string, unknown>} query what the user sees at the moment. The node that belongs to it is selected
   * @param {string} label of the root
   */
  showContent(folders, entries, query, label) {
    const shown = JSON.stringify([folders, entries.map(entry => ({ ...entry, count: 0 })), label]);
    if (this.#pressed && shown !== this.#shown) {
      this.#waiting = [folders, entries, query, label];
      return;
    }
    this.#waiting = null;
    this.#entries = entries;
    if (shown !== this.#shown) {
      this.#shown = shown;
      this.#build(folders, label);
    }
    entries.forEach(({ id, count }) => this.#counts.set(id, count ?? 0));
    this.#showNumbers();
    this.#adapting = true;
    const selected = this.#keyOf(query);
    if (selected === undefined) {
      this.resetSelection();
      this.#adapting = false;
      return;
    }
    const node = this.#nodes.get(selected) ?? this.#nodes.get(null);
    for (let above = node.getParent(); above; above = above.getParent()) {
      above.setOpen(true);
    }
    this.setSelection([node]);
    this.#adapting = false;
  }

  /**
   * Shows how many items there are.
   *
   * @param {number} total
   * @param {Record<string, number>} folders by key, without those that are empty
   */
  showCounts(total, folders) {
    this.#counts = new Map([
      [null, total],
      ...Object.entries(folders),
      ...this.#entries.map(({ id, count }) => [id, count ?? 0])
    ]);
    this.#showNumbers();
  }

  /** Writes the numbers beside the nodes */
  #showNumbers() {
    this.#numbers.forEach((label, key) => label.setValue(String(this.#counts.get(key) || "")));
  }

  /**
   * The node that belongs to a query. A search in a folder or an entry belongs to it.
   *
   * @param {Record<string, unknown>} query
   * @returns {string|null|undefined} its key, or undefined if there is none
   */
  #keyOf(query) {
    const { equals } = qx.lang.Object;
    const { search, folder } = query;
    const inside = Object.fromEntries(Object.entries(query).filter(([name]) => name !== "search"));
    const entry = this.#entries.find(each => equals(each.query, query)) ?? this.#entries.find(each => equals(each.query, inside));
    return entry?.id ?? folder ?? (search || Object.keys(inside).length ? undefined : null);
  }

  /**
   * @param {Array<{key: string, name: string, parent: string|null}>} folders
   * @param {string} label
   */
  #build(folders, label) {
    const open = new Set([...this.#nodes].filter(([, node]) => node.isOpen()).map(([key]) => key));
    const old = this.getRoot();
    this.#adapting = true;
    this.resetSelection();
    this.setRoot(null);
    this.#nodes.forEach((node, key) => key !== null && this.removeOwnedQxObject(node));
    old?.destroy();
    this.#nodes.clear();
    this.#numbers.clear();

    const root = this.#createFolder(null, label);
    root.setOpen(true);
    folders.forEach(({ key, name }) => {
      const node = this.#createFolder(key, name);
      node.setOpen(open.has(key));
      this.addOwnedQxObject(node, key);
    });
    folders.forEach(({ key, parent }) => (this.#nodes.get(parent) ?? root).add(this.#nodes.get(key)));
    this.#entries.forEach(entry => {
      const node = this.#createEntry(entry);
      root.add(node);
      this.addOwnedQxObject(node, entry.id);
    });
    this.setRoot(root);
    this.#adapting = false;
  }

  /**
   * Remembers a node and adds the number of items to it
   *
   * @param {string|null} key
   * @param {qx.ui.tree.core.AbstractTreeItem} node
   */
  #register(key, node) {
    const number = new qx.ui.basic.Label().set({ alignY: "middle", anonymous: true, paddingRight: 8, paddingLeft: 8 });
    node.addWidget(new qx.ui.core.Spacer(), { flex: 1 });
    node.addWidget(number);
    node.setModel(key);
    this.#nodes.set(key, node);
    this.#numbers.set(key, number);
  }

  /**
   * @param {bibliograph.plugins.folders.api.Entry} entry
   * @returns {qx.ui.tree.TreeFile}
   */
  #createEntry({ id, label, icon, drop }) {
    const { ITEMS } = bibliograph.plugins.references.api;
    const node = new qx.ui.tree.TreeFile(label).set({ icon, droppable: Boolean(drop) });
    this.#register(id, node);
    if (drop) {
      node.addListener("dragover", event => {
        if (!event.supportsType(ITEMS) || !drop.accepts()) {
          event.preventDefault();
        }
      });
      node.addListener("drop", event => drop.execute(event.getData(ITEMS)));
    }
    return node;
  }

  /**
   * @param {string|null} key
   * @param {string} name
   * @returns {qx.ui.tree.TreeFolder}
   */
  #createFolder(key, name) {
    const { FOLDER } = bibliograph.plugins.folders.api;
    const { ITEMS } = bibliograph.plugins.references.api;
    const node = new qx.ui.tree.TreeFolder(name).set({ droppable: true, draggable: key !== null });
    this.#register(key, node);
    node.addListener("dragstart", event => {
      event.addType(FOLDER);
      event.addAction("move");
    });
    node.addListener("droprequest", event => event.addData(FOLDER, key));
    node.addListener("dragover", event => {
      // Every item is in "All items" already
      if (!event.supportsType(FOLDER) && !(key !== null && event.supportsType(ITEMS))) {
        event.preventDefault();
      }
    });
    node.addListener("drop", event => {
      if (event.supportsType(FOLDER)) {
        const folder = event.getData(FOLDER);
        if (folder !== key) {
          this.fireDataEvent("dropFolder", { folder, parent: key });
        }
      } else {
        this.fireDataEvent("dropItems", { items: event.getData(ITEMS), folder: key, move: event.getCurrentAction() === "move" });
      }
    });
    return node;
  }
}
