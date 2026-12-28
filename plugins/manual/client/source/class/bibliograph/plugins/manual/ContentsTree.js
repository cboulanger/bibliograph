/**
 * The table of contents: groups with their pages, further pages of a plugin below its first one, and the headings of the open page.
 *
 * Object IDs: each page has its path, with hyphens instead of other characters, such as `docs-user-manual-searching-md`.
 *
 * @typedef {{path: string, title: string, group: string, category: string|null, parent: string, is_off: boolean}} PageInfo
 * @typedef {{level: number, text: string, anchor: string}} Heading
 */
@qx.decorator.Class({
  events: {
    /** The user has chosen a page or a heading, `{page, anchor}` */
    openPage: "qx.event.type.Data"
  },
  include: [qx.locale.MTranslation]
})
class ContentsTree extends qx.ui.tree.Tree {
  /** @type {Map<string, qx.ui.tree.TreeFolder>} by the paths of the pages */
  #pages = new Map();

  /** @type {Map<string, qx.ui.tree.TreeFile>} the headings of the open page, by their anchors */
  #headings = new Map();

  /** @type {string|null} path of the open page */
  #open = null;

  /** @type {string|undefined} path of the first page, which belongs to no group */
  #start;

  /** Whether the program changes the selection */
  #adapting = false;

  constructor() {
    super();
    this.set({ hideRoot: true, rootOpenClose: true, selectionMode: "single", openMode: "none" });
    this.addListener("changeSelection", event => {
      const place = event.getData()[0]?.getModel();
      if (place && !this.#adapting) {
        this.fireDataEvent("openPage", place);
      }
    });
    // A click on a group opens it, as it has no page
    this.addListener("tap", event => {
      const target = qx.ui.core.Widget.getWidgetByElement(event.getOriginalTarget());
      const node = target && this.getTreeItem(target);
      if (node && !node.getModel() && target !== node.getChildControl("open", true)) {
        node.toggleOpen();
      }
    });
  }

  /**
   * @param {PageInfo[]} pages in their order
   */
  showPages(pages) {
    this.#adapting = true;
    this.resetSelection();
    const old = this.getRoot();
    this.setRoot(null);
    this.#pages.forEach(node => this.removeOwnedQxObject(node));
    old?.destroy();
    this.#pages.clear();
    this.#headings.clear();
    this.#open = null;
    this.#start = pages.find(({ group }) => !group)?.path;
    const root = new qx.ui.tree.TreeFolder();
    root.setOpen(true);
    const groups = new Map();
    const findGroup = (id, label, parent) => {
      if (!groups.has(id)) {
        const node = this.#createNode(label, null);
        node.getChildControl("label").setFont("bold");
        parent.add(node);
        groups.set(id, node);
      }
      return groups.get(id);
    };
    for (const { path, title, group, category, parent: first, is_off: isOff } of pages) {
      let parent = group ? findGroup(group, group, root) : root;
      if (category) {
        parent = findGroup(`${group}/${category}`, this.#getCategoryLabel(category), parent);
      }
      parent = this.#pages.get(first) ?? parent;
      const node = this.#createNode(isOff ? this.tr("%1 (switched off)", title) : title, { page: path, anchor: "" });
      if (isOff) {
        node.getChildControl("label").setTextColor("text-disabled");
      }
      parent.add(node);
      this.addOwnedQxObject(node, path.replace(/[^\w-]+/g, "-"));
      this.#pages.set(path, node);
    }
    // The groups with tasks are open, the long list of plugins is closed
    groups.forEach((node, id) => node.setOpen(!pages.some(({ group, category }) => category && (group === id || `${group}/${category}` === id))));
    this.setRoot(root);
    this.#adapting = false;
  }

  /**
   * Selects a page and shows its headings
   *
   * @param {string} path
   * @param {Heading[]} headings
   */
  showOpenPage(path, headings) {
    this.#adapting = true;
    this.resetSelection();
    this.#headings.forEach(node => node.destroy());
    this.#headings.clear();
    this.#open = path;
    const node = this.#pages.get(path);
    if (node) {
      // The headings of the first page are the groups. The others come before the further pages of a plugin
      const isStart = path === this.#start;
      for (const { text, anchor } of (isStart ? [] : headings).filter(({ level }) => level === 2).reverse()) {
        const child = new qx.ui.tree.TreeFile(text).set({ icon: null, model: { page: path, anchor } });
        node.addAtBegin(child);
        this.#headings.set(anchor, child);
      }
      node.setOpen(true);
      this.setSelection([node]);
    }
    this.#adapting = false;
  }

  /**
   * Selects the heading that the user is reading, or the page if there is none in the tree
   *
   * @param {string|null} anchor
   */
  showSection(anchor) {
    const node = this.#headings.get(anchor) ?? this.#pages.get(this.#open);
    if (node && node.isVisible()) {
      this.#adapting = true;
      this.setSelection([node]);
      this.#adapting = false;
    }
  }

  /**
   * @param {string|qx.locale.LocalizedString} label
   * @param {{page: string, anchor: string}|null} model
   * @returns {qx.ui.tree.TreeFolder}
   */
  #createNode(label, model) {
    return new qx.ui.tree.TreeFolder(label).set({ icon: null, iconOpened: null, openSymbolMode: "auto", model });
  }

  /**
   * @param {string} category of plugins
   * @returns {qx.locale.LocalizedString|string}
   */
  #getCategoryLabel(category) {
    const labels = {
      library: this.tr("Libraries and items"),
      exchange: this.tr("Import, export and citations"),
      services: this.tr("Services on the web"),
      interface: this.tr("Settings and appearance"),
      administration: this.tr("Users and maintenance"),
      development: this.tr("For developers"),
      other: this.tr("Other plugins")
    };
    return labels[category] ?? category;
  }
}
