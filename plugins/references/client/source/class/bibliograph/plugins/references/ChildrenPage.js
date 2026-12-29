/**
 * A page of the editor with the notes or the attachments of an item: a list, and beside it what is selected there.
 *
 * Object IDs: `list`, with `item-<n>` for each entry, counted from 0; `toolbar`, below the list, with `add`, and for notes
 * `delete`, and what other plugins add; `viewer`, see {@link bibliograph.plugins.references.ChildView}. The plugin adds `window-<key>` with `viewer` for each
 * browser window.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-add.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-remove.png)
 *
 * @typedef {bibliograph.plugins.references.Child} Child
 */
@qx.define.Class({
  events: {
    /** The user wants to add a note or a file */
    add: "qx.event.type.Event",

    /** The user wants to delete a note. The data is the `Child` */
    remove: "qx.event.type.Data",

    /** The user wants to see something in a browser window. The data is `{child, viewer}` */
    detach: "qx.event.type.Data"
  },
  include: [qx.locale.MTranslation]
})
class ChildrenPage extends qx.ui.container.Composite {
  /** @type {"note"|"attachment"} */
  #kind;

  /** @type {Child[]} */
  #children = [];

  /** @type {qx.ui.form.ListItem[]} the entry of each child */
  #items = [];

  /** @type {string|null} key of a child that was just created */
  #next = null;

  /** Whether the program is changing the list */
  #filling = false;

  /** @type {Array<{show: (child: Child|null) => void}>} buttons of other plugins */
  #buttons = [];

  /** Contains the buttons of other plugins */
  #extras = new qx.ui.container.Composite(new qx.ui.layout.HBox());

  #canAdd = false;
  #canDelete = false;

  /** @type {qx.ui.splitpane.Pane} */
  #panes = new qx.ui.splitpane.Pane("horizontal").set({ decorator: null });

  /**
   * @param {"note"|"attachment"} kind
   */
  constructor(kind) {
    super(new qx.ui.layout.Grow());
    this.#kind = kind;
    const side = new qx.ui.container.Composite(new qx.ui.layout.VBox()).set({ width: 240, minWidth: 120 });
    side.add(this.getQxObject("list"), { flex: 1 });
    side.add(this.getQxObject("toolbar"));
    this.#panes.add(side, 0);
    this.#panes.add(this.getQxObject("viewer"), 1);
    this.add(this.#panes);
    this.getQxObject("toolbar").getQxObject("delete").setVisibility(kind === "note" ? "visible" : "excluded");
  }

  /** @returns {qx.ui.form.List} */
  @qx.define.Object()
  list() {
    const list = new qx.ui.form.List().set({ decorator: null, backgroundColor: "background" });
    list.addListener("changeSelection", () => {
      if (!this.#filling) {
        this.#open(this.#getSelected());
      }
    });
    return list;
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.define.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    const add = (id, label, icon, execute) => {
      const button = new qx.ui.toolbar.Button(label, icon).set({ showFeatures: "icon", toolTipText: label });
      button.addListener("execute", execute);
      toolbar.add(button);
      toolbar.addOwnedQxObject(button, id);
    };
    const label = this.#kind === "note" ? this.tr("Add note") : this.tr("Attach file …");
    add("add", label, "icon/16/actions/list-add.png", () => this.fireEvent("add"));
    add("delete", this.tr("Delete note"), "icon/16/actions/list-remove.png", () => {
      this.getQxObject("viewer").finish();
      this.fireDataEvent("remove", this.#getSelected());
    });
    toolbar.add(this.#extras);
    return toolbar;
  }

  /** @returns {bibliograph.plugins.references.ChildView} */
  @qx.define.Object()
  viewer() {
    const viewer = new bibliograph.plugins.references.ChildView(true);
    viewer.addListener("detach", event => this.fireDataEvent("detach", { child: viewer.getChild(), viewer: event.getData() }));
    return viewer;
  }

  /** @returns {qx.ui.container.Composite} contains the buttons of other plugins */
  getExtras() {
    return this.#extras;
  }

  /**
   * @param {Array<{show: (child: Child|null) => void}>} buttons tells them what is selected
   */
  setButtons(buttons) {
    this.#buttons = buttons;
    this.#updateButtons();
  }

  /** @returns {qx.ui.splitpane.Pane} the list and what is beside it */
  getPanes() {
    return this.#panes;
  }

  /**
   * Shows the children of an item. What is selected stays so.
   *
   * @param {Child[]} children
   * @param {object} rights
   * @param {boolean} rights.canAdd
   * @param {boolean} rights.canDelete
   */
  showChildren(children, { canAdd, canDelete }) {
    const list = this.getQxObject("list");
    const selected = this.getQxObject("viewer").getChild();
    this.#children = children;
    this.#canAdd = canAdd;
    this.#canDelete = canDelete;
    this.#filling = true;
    while (this.#items.length > children.length) {
      const item = this.#items.pop();
      list.removeOwnedQxObject(item);
      list.remove(item);
      item.destroy();
    }
    children.forEach((child, index) => {
      if (!this.#items[index]) {
        const item = new qx.ui.form.ListItem();
        this.#items.push(item);
        list.add(item);
        list.addOwnedQxObject(item, `item-${index}`);
      }
      this.#items[index].set({ label: child.getTitle() || this.tr("Empty note"), icon: ChildrenPage.#iconOf(child), model: child.getKey() });
    });
    this.#filling = false;
    const next = children.find(child => child.getKey() === this.#next);
    if (next) {
      this.#next = null;
    }
    this.#select(next ?? (children.includes(selected) ? selected : null), Boolean(next));
  }

  /**
   * Selects a child that was just created, as soon as it is in the list, and lets the user edit it
   *
   * @param {string} key
   */
  selectNext(key) {
    const child = this.#children.find(each => each.getKey() === key);
    if (child) {
      this.#select(child, true);
    } else {
      this.#next = key;
    }
  }

  /** Selects nothing. What the user is writing is saved */
  deselect() {
    this.#select(null, false);
  }

  /** Saves what the user is writing. Call this when the page moves to another browser window */
  save() {
    this.getQxObject("viewer").save();
  }

  /** Removes everything. What the user is writing is saved */
  clear() {
    this.#next = null;
    this.showChildren([], { canAdd: false, canDelete: false });
  }

  /**
   * @param {Child|null} child
   * @param {boolean} edit whether to start with an editor
   */
  #select(child, edit) {
    const list = this.getQxObject("list");
    const item = this.#items.find(each => each.getModel() === child?.getKey());
    this.#filling = true;
    item ? list.setSelection([item]) : list.resetSelection();
    this.#filling = false;
    this.#open(child, edit);
  }

  /** @returns {Child|null} */
  #getSelected() {
    const key = this.getQxObject("list").getSelection()[0]?.getModel();
    return this.#children.find(child => child.getKey() === key) ?? null;
  }

  /**
   * @param {Child|null} child
   * @param {boolean} [edit]
   */
  #open(child, edit = false) {
    this.getQxObject("viewer").showChild(child, { message: this.#describeEmpty(), edit });
    const toolbar = this.getQxObject("toolbar");
    toolbar.getQxObject("add").setEnabled(this.#canAdd);
    toolbar.getQxObject("delete").setEnabled(this.#canDelete && Boolean(child));
    this.#updateButtons();
  }

  /** Tells the buttons of other plugins what is selected */
  #updateButtons() {
    const child = this.getQxObject("viewer").getChild();
    this.#buttons.forEach(({ show }) => show(child));
  }

  /** @returns {string} what is shown while nothing is selected */
  #describeEmpty() {
    if (this.#kind === "note") {
      return this.#children.length ? this.tr("Select a note to see it here.") : this.tr("This item has no notes.");
    }
    return this.#children.length ? this.tr("Select an attachment to see it here.") : this.tr("This item has no attachments.");
  }

  /**
   * @param {Child} child
   * @returns {string}
   */
  static #iconOf(child) {
    if (child.getKind() === "note") {
      return "@BootstrapIcons/sticky/16";
    }
    const name = child.getFileName().toLowerCase();
    if (!name) {
      return "@BootstrapIcons/link-45deg/16";
    }
    return name.endsWith(".pdf") ? "@BootstrapIcons/file-earmark-pdf/16" : "@BootstrapIcons/file-earmark/16";
  }
}
