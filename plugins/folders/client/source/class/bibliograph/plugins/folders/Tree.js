/**
 * The libraries of a project as a tree with their folders and the numbers of their items. The open library also has the
 * entries of other plugins. Items and folders can be dropped on folders of the open library, and also on other libraries and their
 * folders, which copies them.
 *
 * Changes of other users replace the nodes. While a mouse button is pressed, they wait, because a drag needs its nodes.
 *
 * Events:
 *
 * - `select`: `{library, query}`, what the user wants to see
 * - `expand`: ID of a library whose folders the user wants to see, but which is not open. They may have to be loaded
 * - `reveal`: a node that has to be visible
 * - `menu`: `{isLibrary, left, top}`, the user wants the context menu of the selected node, at this place in the document. If the
 *   node was not selected, `select` comes first
 * - `dropItems`, `copyItems`, `dropFolder`, `copyFolder`: see {@link bibliograph.plugins.folders.Plugin}
 *
 * Object IDs: each library has its ID, and owns its folders by their keys and the entries by their IDs.
 *
 * @typedef {object} Content
 * @property {Array<LibraryContent>} libraries
 * @property {string|null} open ID of the open library
 * @property {boolean} isCurrent whether this tree shows what the user sees. If the open library is in several projects,
 *   only one of them does
 * @property {Record<string, unknown>} query what the table shows
 * @property {bibliograph.plugins.folders.api.Entry[]} entries of other plugins for the open library
 * @property {() => boolean} acceptsCopies whether items and folders can be copied to other libraries now
 *
 * @typedef {object} LibraryContent
 * @property {string} id
 * @property {string} name
 * @property {string|null} owner name of the user to whom it belongs, or null if it should not be shown
 * @property {boolean} isShared whether to show that others can reach it
 * @property {boolean} editable whether the user can change it
 * @property {Array<{key: string, name: string, parent: string|null}>|null} folders sorted by name, or null if they are not known
 * @property {{total: number, folders: Record<string, number>}|null} counts numbers of items, without empty folders
 *
 * @typedef {object} Node
 * @property {qx.ui.tree.core.AbstractTreeItem} widget
 * @property {qx.ui.basic.Label} number
 * @property {string} library
 * @property {string|null} key of the folder or entry, null for the library itself
 */
@qx.define.Class({
  events: {
    select: "qx.event.type.Data",
    expand: "qx.event.type.Data",
    reveal: "qx.event.type.Data",
    menu: "qx.event.type.Data",
    dropItems: "qx.event.type.Data",
    copyItems: "qx.event.type.Data",
    dropFolder: "qx.event.type.Data",
    copyFolder: "qx.event.type.Data"
  }
})
class Tree extends qx.ui.tree.Tree {
  static LIBRARY_ICON = "@BootstrapIcons/collection/14";

  /** @type {Map<string, Node>} by the library and the key, see `#idOf`. This is also the model of a node */
  #nodes = new Map();

  /** @type {bibliograph.plugins.folders.api.Entry[]} */
  #entries = [];

  /** @type {string|null} ID of the open library */
  #open = null;

  /** @type {string|null} key of the folder that the table shows */
  #folder = null;

  /** @type {Set<string>} IDs of the libraries that the user can change */
  #editable = new Set();

  /** @type {() => boolean} */
  #acceptsCopies = () => false;

  /**
   * ID of the node that is dragged. The same library can be in the trees of several projects
   *
   * @type {string|null}
   */
  static #dragged = null;

  /** Whether the program changes the selection or opens nodes */
  #adapting = false;

  /** @type {string} */
  #shown = "";

  /**
   * The node that was made visible, with those above it, so that the user can close these afterwards
   *
   * @type {string|null}
   */
  #revealed = null;

  /** Whether a mouse button or finger is down, so that a drag can be running */
  #pressed = false;

  /** @type {Content|null} what to show after that */
  #waiting = null;

  /** @type {string[]} */
  #listeners = [];

  constructor() {
    super();
    // The tree is as large as its nodes. What contains it scrolls
    this.set({
      decorator: null,
      selectionMode: "single",
      openMode: "none",
      hideRoot: true,
      rootOpenClose: true,
      scrollbarX: "off",
      scrollbarY: "off",
      width: null,
      height: null,
      minHeight: 0,
      allowShrinkX: false,
      allowShrinkY: false
    });
    this.addListener("changeSelection", event => this.#onSelect(event.getData()[0]));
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
   * Shows libraries and folders. Nodes that were open stay open.
   *
   * @param {Content} content
   */
  showContent(content) {
    const { libraries, open, isCurrent, query, entries } = content;
    // Known at once, because it decides what can be dragged, and where it can be dropped
    this.#open = open;
    this.#folder = query.folder ?? null;
    this.#editable = new Set(libraries.filter(({ editable }) => editable).map(({ id }) => id));
    this.#acceptsCopies = content.acceptsCopies;
    const shown = JSON.stringify([
      libraries.map(({ id, name, owner, isShared, folders }) => [id, name, owner, isShared, folders]),
      open,
      entries.map(entry => ({ ...entry, count: 0 }))
    ]);
    if (this.#pressed && shown !== this.#shown) {
      this.#waiting = content;
      return;
    }
    this.#waiting = null;
    this.#entries = entries;
    if (shown !== this.#shown) {
      this.#shown = shown;
      this.#build(libraries);
    }
    this.#showNumbers(libraries);
    this.#showSelection(isCurrent ? this.#find(query) : null);
  }

  /** Closes all libraries and folders */
  collapseAll() {
    this.#nodes.forEach(({ widget }) => widget.setOpen(false));
  }

  /**
   * The key Left leads to the node above, but the uppermost one is invisible here
   *
   * @override
   * @param {qx.event.type.KeySequence} event
   */
  _onKeyPress(event) {
    const [node] = this.getSelection();
    const isTopmost = node?.getParent() === this.getRoot() && !(node?.isOpenable() && node.isOpen());
    if (event.getKeyIdentifier() !== "Left" || !isTopmost) {
      super._onKeyPress(event);
    }
  }

  /**
   * Shows what has waited for the end of a drag
   */
  #release() {
    this.#pressed = false;
    if (this.#waiting && !this.isDisposed()) {
      this.showContent(this.#waiting);
    }
  }

  /**
   * @param {qx.ui.tree.core.AbstractTreeItem|undefined} widget
   */
  #onSelect(widget) {
    const node = this.#nodes.get(widget?.getModel());
    if (this.#adapting || !node) {
      return;
    }
    const { library, key } = node;
    const entry = this.#entries.find(({ id }) => id === key);
    this.fireDataEvent("select", { library, query: entry?.query ?? (key === null ? {} : { folder: key }) });
  }

  /**
   * @param {string} library
   * @param {string|null} key
   * @returns {string}
   */
  #idOf(library, key) {
    return key === null ? library : `${library}/${key}`;
  }

  /**
   * The node that belongs to a query. A search in a folder or an entry belongs to it.
   *
   * @param {Record<string, unknown>} query
   * @returns {string|null} its ID, or null if there is none
   */
  #find(query) {
    const { equals } = qx.lang.Object;
    const { search, folder } = query;
    const inside = Object.fromEntries(Object.entries(query).filter(([name]) => name !== "search"));
    const entry = this.#entries.find(each => equals(each.query, query)) ?? this.#entries.find(each => equals(each.query, inside));
    const key = entry?.id ?? folder ?? null;
    if (!this.#open || (key === null && (search || Object.keys(inside).length))) {
      return null;
    }
    const id = this.#idOf(this.#open, key);
    return this.#nodes.has(id) ? id : this.#open;
  }

  /**
   * Selects a node. If it is another one than before, or at another place, it also becomes visible, and a library shows its
   * folders.
   *
   * @param {string|null} id
   */
  #showSelection(id) {
    const node = this.#nodes.get(id);
    const path = [];
    for (let above = node?.widget; above; above = above.getParent()) {
      path.push(above.getModel());
    }
    const place = path.join(" ");
    this.#adapting = true;
    if (!node) {
      this.resetSelection();
    } else {
      const wasOpen = new Map([...this.#nodes.values()].map(({ widget }) => [widget, widget.isOpen()]));
      this.setSelection([node.widget]);
      if (place === this.#revealed) {
        // qooxdoo has opened the nodes above it, but the user has closed them
        wasOpen.forEach((isOpen, widget) => widget.setOpen(isOpen));
      } else {
        if (node.key === null) {
          node.widget.setOpen(true);
        }
        this.fireDataEvent("reveal", node.widget);
      }
    }
    this.#revealed = node ? place : null;
    this.#adapting = false;
  }

  /**
   * Writes the numbers of items beside the nodes
   *
   * @param {LibraryContent[]} libraries
   */
  #showNumbers(libraries) {
    const counts = new Map(libraries.map(library => [library.id, library.counts]));
    this.#nodes.forEach(({ library, key, number }) => {
      const { total, folders } = counts.get(library) ?? { total: 0, folders: {} };
      const entry = library === this.#open && this.#entries.find(({ id }) => id === key);
      number.setValue(String((entry ? entry.count : key === null ? total : folders[key]) || ""));
    });
  }

  /**
   * @param {LibraryContent[]} libraries
   */
  #build(libraries) {
    const open = new Set([...this.#nodes].filter(([, { widget }]) => widget.isOpen()).map(([id]) => id));
    const old = this.getRoot();
    this.#adapting = true;
    this.resetSelection();
    this.setRoot(null);
    this.#nodes.forEach(({ widget, library, key }) => {
      const owner = key === null ? this : this.#nodes.get(library).widget;
      owner.removeOwnedQxObject(widget);
    });
    old?.destroy();
    this.#nodes.clear();

    const root = new qx.ui.tree.TreeFolder();
    root.setOpen(true);
    libraries.forEach(library => root.add(this.#createLibrary(library)));
    this.setRoot(root);
    this.#nodes.forEach(({ widget }, id) => widget.setOpen(open.has(id)));
    this.#adapting = false;
  }

  /**
   * @param {LibraryContent} library
   * @returns {qx.ui.tree.TreeFolder} with everything in it
   */
  #createLibrary({ id: library, name, owner, isShared, folders }) {
    const people = new qx.ui.basic.Image("@BootstrapIcons/people/14").set({ alignY: "middle", toolTipText: this.tr("Shared with others") });
    people.setVisibility(isShared ? "visible" : "excluded");
    const node = this.#createFolder(library, null, name, [people]);
    const { escape } = qx.bom.String;
    if (owner) {
      node.getChildControl("label").set({ rich: true, wrap: false });
      node.setLabel(`${escape(name)}<br><small style="opacity: 0.7; font-weight: normal">${escape(owner)}</small>`);
    }
    node.set({
      icon: Tree.LIBRARY_ICON,
      iconOpened: Tree.LIBRARY_ICON,
      // Without knowing the folders, the user has to be able to ask for them
      openSymbolMode: folders ? "auto" : "always"
    });
    node.addListener("changeOpen", event => {
      if (event.getData() && !this.#adapting && library !== this.#open) {
        this.fireDataEvent("expand", library);
      }
    });
    this.addOwnedQxObject(node, library);
    (folders ?? []).forEach(({ key, name }) => node.addOwnedQxObject(this.#createFolder(library, key, name), key));
    (folders ?? []).forEach(({ key, parent }) => {
      const above = this.#nodes.get(this.#idOf(library, parent))?.widget ?? node;
      above.add(this.#nodes.get(this.#idOf(library, key)).widget);
    });
    if (library === this.#open) {
      node.getChildControl("label").setFont("bold");
      this.#entries.forEach(entry => {
        const widget = this.#createEntry(library, entry);
        node.add(widget);
        node.addOwnedQxObject(widget, entry.id);
      });
    }
    return node;
  }

  /**
   * Remembers a node and adds the number of items to it
   *
   * @param {string} library
   * @param {string|null} key
   * @param {qx.ui.tree.core.AbstractTreeItem} widget
   * @param {qx.ui.core.Widget[]} [signs] what to show before the number
   */
  #register(library, key, widget, signs = []) {
    const number = new qx.ui.basic.Label().set({ alignY: "middle", anonymous: true, paddingRight: 8, paddingLeft: 8 });
    widget.addWidget(new qx.ui.core.Spacer(), { flex: 1 });
    signs.forEach(sign => widget.addWidget(sign));
    widget.addWidget(number);
    const id = this.#idOf(library, key);
    widget.setModel(id);
    this.#nodes.set(id, { widget, number, library, key });
    widget.addListener("contextmenu", event => {
      event.stop();
      this.setSelection([widget]);
      this.fireDataEvent("menu", { isLibrary: key === null, left: event.getDocumentLeft(), top: event.getDocumentTop() });
    });
  }

  /**
   * @param {string} library
   * @param {bibliograph.plugins.folders.api.Entry} entry
   * @returns {qx.ui.tree.TreeFile}
   */
  #createEntry(library, { id, label, icon, drop }) {
    const { ITEMS } = bibliograph.plugins.references.api;
    const node = new qx.ui.tree.TreeFile(label).set({ icon, droppable: Boolean(drop) });
    this.#register(library, id, node);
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
   * Whether something can be dropped on a library or folder, and would change anything there
   *
   * @param {string} library
   * @param {string|null} key null for the library itself, on which folders can be dropped to bring them to the top
   * @param {qx.event.type.Drag} event
   * @returns {boolean}
   */
  #accepts(library, key, event) {
    if (!this.#editable.has(library)) {
      return false;
    }
    const isOpen = library === this.#open;
    if (event.supportsType(bibliograph.plugins.folders.api.FOLDER)) {
      if (!isOpen) {
        return this.#acceptsCopies();
      }
      // Not on itself or on what is in it
      let above = this.#nodes.get(this.#idOf(library, key))?.widget;
      while (above && above.getModel() !== Tree.#dragged) {
        above = above.getParent();
      }
      return !above;
    }
    if (!event.supportsType(bibliograph.plugins.references.api.ITEMS)) {
      return false;
    }
    // Every item is in the open library already
    return isOpen ? key !== null && key !== this.#folder : this.#acceptsCopies();
  }

  /**
   * @param {string} library
   * @param {string|null} key null for the library itself
   * @param {string} name
   * @param {qx.ui.core.Widget[]} [signs] see {@link #register}
   * @returns {qx.ui.tree.TreeFolder}
   */
  #createFolder(library, key, name, signs) {
    const { FOLDER } = bibliograph.plugins.folders.api;
    const { ITEMS } = bibliograph.plugins.references.api;
    const node = new qx.ui.tree.TreeFolder(name).set({ droppable: true, draggable: key !== null });
    this.#register(library, key, node, signs);
    // What is dragged always belongs to the open library
    const isOpen = () => library === this.#open;
    node.addListener("dragstart", event => {
      if (!isOpen()) {
        event.preventDefault();
        return;
      }
      Tree.#dragged = this.#idOf(library, key);
      event.addType(FOLDER);
      event.addAction("move");
    });
    node.addListener("droprequest", event => event.addData(FOLDER, key));
    node.addListener("dragover", event => {
      if (!this.#accepts(library, key, event)) {
        event.preventDefault();
      } else if (!isOpen()) {
        bibliograph.api.showDropAction("copy");
      }
    });
    node.addListener("drop", event => {
      if (event.supportsType(FOLDER)) {
        const folder = event.getData(FOLDER);
        if (!isOpen()) {
          this.fireDataEvent("copyFolder", { sourceFolder: folder, library, folder: key });
        } else if (folder !== key) {
          this.fireDataEvent("dropFolder", { folder, parent: key });
        }
      } else if (!isOpen()) {
        this.fireDataEvent("copyItems", { items: event.getData(ITEMS), library, folder: key });
      } else {
        this.fireDataEvent("dropItems", { items: event.getData(ITEMS), folder: key, move: event.getCurrentAction() === "move" });
      }
    });
    return node;
  }
}
