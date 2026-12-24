/**
 * The folders as a tree below "All items". Items and folders can be dropped on a folder.
 *
 * Changes of other users replace the nodes. While a mouse button is pressed, they wait, because a drag needs its nodes.
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.folders.Tree",
  events: { select: "qx.event.type.Data", dropItems: "qx.event.type.Data", dropFolder: "qx.event.type.Data" }
})
class Tree extends qx.ui.tree.Tree {
  /** @type {Map<string|null, qx.ui.tree.TreeFolder>} by the key of the folder, null for all items */
  #nodes = new Map();

  /** Whether the program changes the selection */
  #adapting = false;

  /** @type {string} */
  #shown = "";

  /** Whether a mouse button or finger is down, so that a drag can be running */
  #pressed = false;

  /** @type {Parameters<Tree["showFolders"]>|null} what to show after that */
  #waiting = null;

  /** @type {string[]} */
  #listeners = [];

  constructor() {
    super();
    this.set({ decorator: null, selectionMode: "single", openMode: "none" });
    this.addListener("changeSelection", event => {
      const node = event.getData()[0];
      if (!this.#adapting && node) {
        this.fireDataEvent("select", node.getModel());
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
      this.showFolders(...this.#waiting);
    }
  }

  /**
   * Shows folders. Those that were open stay open.
   *
   * @param {Array<{key: string, name: string, parent: string|null}>} folders sorted by name
   * @param {string|null|undefined} selected key of the open folder, null for all items, undefined for something else
   * @param {string} label of the root
   */
  showFolders(folders, selected, label) {
    const shown = JSON.stringify([folders, label]);
    if (this.#pressed && shown !== this.#shown) {
      this.#waiting = [folders, selected, label];
      return;
    }
    this.#waiting = null;
    if (shown !== this.#shown) {
      this.#shown = shown;
      this.#build(folders, label);
    }
    this.#adapting = true;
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

    const root = this.#createNode(null, label);
    root.setOpen(true);
    folders.forEach(({ key, name }) => {
      const node = this.#createNode(key, name);
      node.setOpen(open.has(key));
      this.addOwnedQxObject(node, key);
    });
    folders.forEach(({ key, parent }) => (this.#nodes.get(parent) ?? root).add(this.#nodes.get(key)));
    this.setRoot(root);
    this.#adapting = false;
  }

  /**
   * @param {string|null} key
   * @param {string} name
   * @returns {qx.ui.tree.TreeFolder}
   */
  #createNode(key, name) {
    const { FOLDER } = bibliograph.plugins.folders.api;
    const { ITEMS } = bibliograph.plugins.references.api;
    const node = new qx.ui.tree.TreeFolder(name).set({ droppable: true, draggable: key !== null });
    node.setModel(key);
    this.#nodes.set(key, node);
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
