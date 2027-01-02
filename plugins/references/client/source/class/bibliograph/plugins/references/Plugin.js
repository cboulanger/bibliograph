/**
 * The client side: table and editor.
 *
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.references.api.state;

  /** Key of the types of items that the user has created last, among the values of the plugin `preferences` */
  static RECENT_TYPES = "references.recent_types";

  /** The menu "New" starts with these, until the user has created others */
  static USUAL_TYPES = ["journalArticle", "book", "bookSection"];

  /** What the address of the page calls the trash. All other lists have the ID of an `ItemSet` on the server */
  static TRASH = "trash";

  /** @type {bibliograph.plugins.references.Draft|null} the item in the editor */
  #draft = null;

  /** @type {{edit: Function, files: Function}|null} what another plugin contributes to link names */
  #linker = null;

  /** @type {{edit: Function, files: Function}|null} the same, if the open library can store the links */
  #offered = null;

  /** @type {Map<string, bibliograph.plugins.references.Child>} notes and attachments that are shown, by library and key */
  #children = new Map();

  /** @type {Map<string, {native: qx.ui.window.NativeWindow, view: bibliograph.plugins.references.ChildView}>} the same for those in browser windows */
  #windows = new Map();

  /** @type {bibliograph.plugins.references.ChildView.Viewer[]} what other plugins contribute */
  #viewers = [];

  /** @type {Array<{id: string, widget: qx.ui.menu.Button, section: string}>} the present entries for types in the menu "New" */
  #recent = [];

  /** @type {Array<{id: string, plugin: string}>} the pages of the editor that other plugins contribute */
  #pages = [];

  /** Whether the window about the library is open */
  #hasInfo = false;

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.toolbar)
  buttons() {
    this.newButton = new bibliograph.SplitButton(this.tr("New"), "@BootstrapIcons/plus-lg/16");
    this.importButton = new bibliograph.SplitButton(this.tr("Import"), "@BootstrapIcons/download/16");
    this.queryButton = new qx.ui.toolbar.MenuButton(this.tr("Query"), "@BootstrapIcons/search/16", new qx.ui.menu.Menu());
    this.toolsButton = new qx.ui.toolbar.MenuButton(this.tr("Tools"), "@BootstrapIcons/wrench/16", new qx.ui.menu.Menu());
    // Usually has no entries. If it was visible until the menus are filled, the labels in the toolbar could flicker
    this.toolsButton.exclude();
    if (this.context.isVisitor) {
      return [{ id: "references-query", widget: this.queryButton, section: "more" }];
    }
    return [
      { id: "references-new", widget: this.newButton, section: "add" },
      { id: "references-import", widget: this.importButton, section: "add" },
      { id: "references-query", widget: this.queryButton, section: "more" },
      { id: "references-tools", widget: this.toolsButton, section: "more" }
    ];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.libraryMenu)
  libraryButtons() {
    const command = this.context.command({
      label: this.tr("Info"),
      icon: "@BootstrapIcons/info-circle/16",
      right: "view",
      execute: () => this.showLibraryInfo()
    });
    this.infoButton = new qx.ui.menu.Button(null, null, command);
    if (this.context.isVisitor) {
      return [];
    }
    return [{ id: "references-info", widget: this.infoButton, order: -10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.tabview.Page, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.workspace)
  pages() {
    const { state } = bibliograph.plugins.references.api;
    const { Editor } = bibliograph.plugins.references;
    const page = new qx.ui.tabview.Page(this.tr("References"));
    page.setLayout(new qx.ui.layout.Grow());
    this.list = this.#createList();
    this.notes = this.#createChildrenPage("note", parent => this.#addNote(parent));
    this.attachments = this.#createChildrenPage("attachment", parent => this.attachFile(parent));
    this.editor = new Editor({ notes: this.notes, attachments: this.attachments }, (holdings, linker) => this.#editHoldings(holdings, linker));
    this.editor.addListener("edited", event => this.#save(this.#draft, event.getData()));
    this.editor.addListener("convert", event => this.#convert(this.#draft, event.getData()));
    this.editor.addListener("choosePage", event => this.#attempt(() => this.context.call(bibliograph.plugins.references.api.actions.showPage, event.getData())));
    this.editor.addListener("blocked", () => this.#explainBlocking());
    this.context.signal.addEventListener("abort", () => this.editor.closeWindows(), { once: true });
    this.panes = new qx.ui.splitpane.Pane("vertical").set({ decorator: null });
    this.panes.add(this.list, 1);
    this.panes.add(this.editor, 1);
    page.add(this.panes);
    page.addOwnedQxObject(this.list, "list");
    page.addOwnedQxObject(this.editor, "editor");
    this.context.bind(state.info, this.table, "enabled", { converter: Boolean });
    return [{ id: "references", widget: page, order: -10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, widths?: Array<number|string>}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.layout)
  layout() {
    return [
      { id: "references.panes", widget: this.panes },
      { id: "references.notes", widget: this.notes.getPanes() },
      { id: "references.attachments", widget: this.attachments.getPanes() },
      { id: "references.table", widget: this.table, widths: bibliograph.plugins.references.Table.WIDTHS }
    ];
  }

  /**
   * @returns {Array<{id: string, order: number, part: bibliograph.AddressPart, open: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.address)
  addressParts() {
    const { state, actions } = bibliograph.plugins.references.api;
    const create = (key, converter) => {
      const part = new bibliograph.AddressPart();
      this.context.bind(key, part, "value", { converter });
      return part;
    };
    const list = create(state.query, ({ trashed, among }) => (trashed ? Plugin.TRASH : among ?? null));
    const item = create(state.selection, selection => (selection.length === 1 ? selection[0] : null));
    const page = create(state.page, id => (id === "main" ? null : id));
    return [
      { id: "list", order: 40, part: list, open: (id, { signal }) => this.#openList(id, signal) },
      { id: "item", order: 60, part: item, open: key => this.#openItem(key) },
      { id: "page", order: 70, part: page, open: id => this.context.call(actions.showPage, id ?? "main") }
    ];
  }

  // State that follows from other state

  /**
   * @param {{library: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<{schema: bibliograph.plugins.references.Schema.SchemaData, can_edit: boolean, can_add_files: boolean}>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.references.api.state.info, [
    bibliograph.api.state.library,
    bibliograph.plugins.references.api.state.infoRevision
  ])
  describeLibrary({ library }, { signal }) {
    return library ? this.context.request("describe_library", { library }, { signal }) : null;
  }

  /**
   * @param {{info: {can_edit: boolean}|null, right: string|null}} state
   * @returns {boolean}
   */
  @bibliograph.annotation.computed(bibliograph.plugins.references.api.state.editable, [
    bibliograph.plugins.references.api.state.info,
    bibliograph.api.state.right
  ])
  mayEdit({ info, right }) {
    return Boolean(info?.can_edit) && ["edit", "manage"].includes(right);
  }

  /**
   * Fetches changes of the system that the library belongs to. The server announces what it has found.
   *
   * @param {{library: string|null, right: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<string>} the problem, if there is one
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.references.api.state.problem, [
    bibliograph.api.state.library,
    bibliograph.api.state.right,
    bibliograph.plugins.references.api.state.refreshes
  ])
  async fetchChanges({ library, right }, { signal }) {
    // Visitors see what is there
    if (!library || right === "visit") {
      return "";
    }
    try {
      await this.context.request("refresh_library", { library }, { signal });
      return "";
    } catch (error) {
      return error.message;
    }
  }

  /** @returns {Record<string, string>} another library starts with all items */
  @bibliograph.annotation.computed(
    bibliograph.plugins.references.api.state.query,
    [bibliograph.api.state.library],
    { editable: true }
  )
  allItems() {
    return {};
  }

  /** @returns {string[]} other items start without a selection */
  @bibliograph.annotation.computed(
    bibliograph.plugins.references.api.state.selection,
    [bibliograph.api.state.library, bibliograph.plugins.references.api.state.query],
    { editable: true }
  )
  noSelection() {
    return [];
  }

  /**
   * @param {{library: string|null, selection: string[]}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<bibliograph.plugins.references.Draft.Item|null>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.references.api.state.item, [
    bibliograph.api.state.library,
    bibliograph.plugins.references.api.state.selection,
    bibliograph.plugins.references.api.state.itemRevision
  ])
  async loadItem({ library, selection }, { signal }) {
    if (!library || selection.length !== 1) {
      return null;
    }
    let item = null;
    try {
      item = await this.context.request("get_item", { library, key: selection[0] }, { signal });
    } catch (error) {
      if (error.code !== "not_found") {
        throw error;
      }
    }
    if (!item || (item.trashed && !this.context.get(bibliograph.plugins.references.api.state.query).trashed)) {
      this.#draft = null;
      this.editor.clear();
      this.editor.showMessage(item ? this.tr("This item is in the trash.") : this.tr("This item was deleted."));
      return null;
    }
    return item;
  }

  /**
   * @param {{item: bibliograph.plugins.references.Draft.Item|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<{item: string, list: bibliograph.plugins.references.Draft.Item[]}>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.references.api.state.children, [
    bibliograph.plugins.references.api.state.item,
    bibliograph.plugins.references.api.state.revision
  ])
  async loadChildren({ item }, { signal }) {
    if (!item) {
      return null;
    }
    const library = this.context.get(bibliograph.api.state.library);
    return { item: item.key, list: await this.context.request("list_children", { library, key: item.key }, { signal }) };
  }

  /**
   * @param {{item: bibliograph.plugins.references.Draft.Item|null, right: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<{item: string, list: bibliograph.plugins.references.PeopleLine.Contributor[]}>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.references.api.state.people, [
    bibliograph.plugins.references.api.state.item,
    bibliograph.api.state.right,
    // The item itself is not loaded again after changes of the user
    bibliograph.plugins.references.api.state.revision
  ])
  async loadPeople({ item, right }, { signal }) {
    if (!item || !right || right === "visit") {
      return null;
    }
    const library = this.context.get(bibliograph.api.state.library);
    try {
      return { item: item.key, list: await this.context.request("list_people", { library, key: item.key }, { signal }) };
    } catch (error) {
      if (error.code === "not_found") {
        return null; // Somebody has just deleted the item
      }
      throw error;
    }
  }

  // Showing the state

  /**
   * @param {{people: {item: string, list: bibliograph.plugins.references.PeopleLine.Contributor[]}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.references.api.state.people)
  showPeople({ people }) {
    if (people && people.item === this.#draft?.item.key) {
      this.editor.showPeople(people.list);
    }
  }

  /**
   * @param {{libraries: Array<{id: string, name: string}>, library: string|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.libraries, bibliograph.api.state.library)
  showLibrary({ libraries, library }) {
    this.list.getQxObject("location/library").setValue(libraries.find(({ id }) => id === library)?.name ?? "");
  }

  /**
   * @param {{info: {schema: bibliograph.plugins.references.Schema.SchemaData}|null, editable: boolean}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.references.api.state.info,
    bibliograph.plugins.references.api.state.editable
  )
  offerTypes({ info, editable }) {
    const add = this.list.getQxObject("toolbar/add");
    add.setEnabled(editable);
    this.#offerAllTypes(add, info);
  }

  /**
   * Fills the menu "New" of the toolbar. The type that the user has created last is at the top, so a click on the button
   * creates another one
   *
   * @param {{info: {schema: bibliograph.plugins.references.Schema.SchemaData}|null, editable: boolean,
   *   values: Record<string, unknown>}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.references.api.state.info,
    bibliograph.plugins.references.api.state.editable,
    bibliograph.plugins.preferences.api.state.values
  )
  offerRecentTypes({ info, editable }) {
    const types = info ? Plugin.#types(info) : [];
    const known = this.#recentTypes().filter(type => types.some(each => each.type === type));
    const entries = known.map(type => {
      const { label } = types.find(each => each.type === type);
      return { id: `references-${type}`, widget: this.#createTypeButton(type, label).set({ enabled: editable }), section: "items" };
    });
    const all = new qx.ui.menu.Button(this.tr("All types")).set({ enabled: editable });
    this.#offerAllTypes(all, info);
    // `setOwn` is there from the phase `ready` on
    this.#recent = [...entries, { id: "references-types", widget: all, section: "items", order: 10 }];
    this.newMenu?.setOwn(this.#recent);
  }

  /** Loads the rows */
  @bibliograph.annotation.observe(
    bibliograph.plugins.references.api.state.info,
    bibliograph.plugins.references.api.state.query,
    bibliograph.plugins.references.api.state.revision
  )
  showItems() {
    this.table.getTableModel().reloadData();
  }

  /**
   * @param {{selection: string[]}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.references.api.state.selection)
  showSelection({ selection }) {
    this.table.showSelection(selection);
    if (this.#draft && (selection.length !== 1 || selection[0] !== this.#draft.item.key)) {
      this.#draft = null;
      this.editor.clear();
    }
    if (!this.#draft) {
      const { text } = (this.context.isVisitor && this.context.get(bibliograph.api.state.publicAccess)) || {};
      const messages = [text || this.tr("No item is selected."), "", this.tr("%1 items are selected.", selection.length)];
      this.editor.showMessage(messages[Math.min(selection.length, 2)]);
    }
  }

  /**
   * @param {{item: bibliograph.plugins.references.Draft.Item|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.references.api.state.item,
    bibliograph.plugins.references.api.state.editable
  )
  showItem({ item }) {
    if (!item) {
      return; // It is being loaded, or `showSelection` has cleared the editor
    }
    if (this.#draft?.item.key === item.key) {
      this.#draft.update(item);
    } else {
      this.#draft = this.#createDraft(item);
      this.editor.showMessage("");
    }
    this.#showDraft(this.#draft);
  }

  /**
   * @param {{children: {item: string, list: bibliograph.plugins.references.Draft.Item[]}|null, editable: boolean,
   *   info: {can_add_files: boolean}|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.references.api.state.children,
    bibliograph.plugins.references.api.state.editable,
    bibliograph.plugins.references.api.state.info
  )
  showChildren({ children, editable, info }) {
    if (children && children.item === this.#draft?.item.key) {
      const canSaveFiles = editable && Boolean(info?.can_add_files);
      const shown = children.list.map(item => this.#getChild(item, editable, canSaveFiles));
      const [notes, attachments] = ["note", "attachment"].map(kind => shown.filter(child => child.getKind() === kind));
      this.notes.showChildren(notes, { canAdd: editable, canDelete: editable });
      this.attachments.showChildren(attachments, { canAdd: canSaveFiles, canDelete: false });
      this.editor.showNumbers(notes.length, attachments.length);
      for (const [id, child] of this.#children) {
        if (!shown.includes(child) && !this.#windows.has(id)) {
          this.#children.delete(id);
        }
      }
    }
  }

  /** Shows what other plugins contribute, and lets users link names, if a plugin offers it */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchContributions() {
    const { points } = bibliograph.plugins.references.api;
    const [location, status, menu] = ["location", "toolbar/status", "toolbar/menu"].map(id => this.list.getQxObject(id));
    this.context.fill(points.location, location, { container: this.list.getLabels("location") });
    this.context.fill(points.status, status, { container: this.list.getLabels("status") });
    this.context.fill(points.itemMenu, menu, { container: menu.getMenu(), frame: menu });
    this.context.fillMenu(points.importMenu, this.importButton);
    this.newMenu = this.context.fillMenu(points.newMenu, this.newButton, { sections: [{ id: "items" }, { id: "other" }] });
    this.newMenu.setOwn(this.#recent);
    const sections = [
      { id: "items", label: this.tr("Selected items") },
      { id: "all", label: this.tr("All libraries") }
    ];
    this.context.fillMenu(points.queryMenu, this.queryButton, { sections });
    this.context.fillMenu(points.toolsMenu, this.toolsButton, { sections });
    this.context.fill(points.editorPages, this.editor, { container: this.editor.getPages() });
    this.context.watch(points.editorPages, pages => {
      this.editor.setOtherPages(pages);
      this.#pages = pages;
      this.#showDraft(this.#draft);
    });
    this.context.fill(points.attachmentButtons, this.attachments.getQxObject("toolbar"), { container: this.attachments.getExtras() });
    this.context.watch(points.attachmentButtons, buttons => this.attachments.setButtons(buttons));
    this.context.watch(points.viewers, viewers => {
      this.#viewers = viewers;
      const views = [...[this.notes, this.attachments].map(page => page.getQxObject("viewer")), ...[...this.#windows.values()].map(({ view }) => view)];
      views.forEach(view => view.setViewers(viewers));
    });
    this.context.watch(points.names, ([linker]) => {
      this.#linker = linker ?? null;
      this.offerNames({ info: this.context.get(bibliograph.plugins.references.api.state.info) });
    });
  }

  /**
   * Lets the user link names, if a plugin offers it and the library can store the links
   *
   * @param {{info: {schema: bibliograph.plugins.references.Schema.SchemaData}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.references.api.state.info)
  offerNames({ info }) {
    const linker = info?.schema.identifiers ? this.#linker : null;
    if (info && linker !== this.#offered) {
      this.#offered = linker;
      this.#setLinker(linker);
    }
  }

  /**
   * @param {{edit: bibliograph.plugins.references.Editor.EditLinks, files: () => Promise<Array<{prefix: string, label: string}>>}|null} linker
   * @returns {Promise<void>}
   */
  async #setLinker(linker) {
    // Without them, the form shows where the identifiers come from
    const files = linker ? await linker.files().catch(() => []) : [];
    if (linker === this.#offered && !this.context.signal.aborted) {
      this.editor.setLinker(linker ? options => this.#attempt(() => linker.edit(options)) : null, files);
      this.#showDraft(this.#draft);
    }
  }

  // Actions

  /**
   * @param {Record<string, string>} query
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.show)
  show(query, { set }) {
    set({ query });
  }

  /**
   * @param {string[]} keys
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.select)
  select(keys, { set }) {
    set({ selection: keys });
  }

  /**
   * @param {string} type
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.add)
  async add(type, { set }) {
    const { state } = bibliograph.plugins.references.api;
    const library = this.context.get(bibliograph.api.state.library);
    // In a search or in the trash, the new item would not appear
    const { folder } = this.context.get(state.query);
    const query = folder ? { folder } : {};
    const [result] = await this.context.request("save_items", { library, body: [{ type, folders: folder ? [folder] : [] }] });
    if (result.status !== "saved") {
      throw new Error(result.message);
    }
    this.#rememberType(type);
    if (library === this.context.get(bibliograph.api.state.library)) {
      const same = JSON.stringify(query) === JSON.stringify(this.context.get(state.query));
      set({ query: same ? this.context.get(state.query) : query, selection: [result.key] });
    }
  }

  /**
   * @param {{key: string, parts: Record<string, {from: unknown, to: unknown}>}} change
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.edit)
  async edit({ key, parts }) {
    if (this.#draft?.item.key !== key) {
      throw new Error(this.tr("This item is not open any more, so the change was not saved.").toString());
    }
    await this.#save(this.#draft, parts);
  }

  /**
   * @param {string} id
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.showPage)
  showPage(id, { set }) {
    if (this.editor.showPage(id)) {
      set({ page: id });
    }
  }

  /**
   * @param {Record<string, number>} versions
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.remove)
  async remove(versions, { set }) {
    const { state } = bibliograph.plugins.references.api;
    const library = this.context.get(bibliograph.api.state.library);
    const results = await this.context.request("delete_items", { library, body: versions });
    const kept = results.filter(({ status }) => status !== "saved");
    if (library === this.context.get(bibliograph.api.state.library)) {
      const gone = results.filter(({ status }) => status === "saved").map(({ key }) => key);
      set({ selection: this.context.get(state.selection).filter(key => !gone.includes(key)) });
    }
    if (kept.length) {
      throw new Error(this.tr("%1 items were not deleted: %2", kept.length, kept[0].message).toString());
    }
  }

  /**
   * @param {{item?: boolean, info?: boolean}|undefined} what
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.reload)
  reload(what, { set }) {
    const { state } = bibliograph.plugins.references.api;
    set({
      revision: this.context.get(state.revision) + 1,
      itemRevision: this.context.get(state.itemRevision) + (what?.item ? 1 : 0),
      infoRevision: this.context.get(state.infoRevision) + (what?.info ? 1 : 0)
    });
  }

  /**
   * @returns {Promise<Array<{prefix: string, label: string}>>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.listAuthorityFiles)
  async listAuthorityFiles() {
    // Without them, the links show where the identifiers come from
    return this.#linker ? this.#linker.files().catch(() => []) : [];
  }

  /**
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.references.api.actions.refresh)
  refresh({ set }) {
    const { state } = bibliograph.plugins.references.api;
    set({
      revision: this.context.get(state.revision) + 1,
      itemRevision: this.context.get(state.itemRevision) + 1,
      refreshes: this.context.get(state.refreshes) + 1
    });
  }

  // Events

  /**
   * @param {{library: string, version: number, items: string[], many: boolean, names: boolean}} event
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  async noticeChange({ library, version, items, many, names }) {
    this.#reloadWindows(child => child.getLibrary() === library && (many || items.includes(child.getKey())));
    if (library === this.context.get(bibliograph.api.state.library) && (items.length || many || names)) {
      const shown = this.#draft?.item;
      const item = Boolean(shown) && (names || many || (items.includes(shown.key) && shown.version < version));
      await this.context.call(bibliograph.plugins.references.api.actions.reload, { item });
    }
  }

  /**
   * Changes may have been missed while there was no connection
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async reloadAll() {
    this.#reloadWindows(() => true);
    await this.context.call(bibliograph.plugins.references.api.actions.reload, { item: true });
  }

  // Links

  /**
   * Follows a link to the trash or to items that a plugin determines
   *
   * @param {string|null} id null if the link is about something else
   * @param {AbortSignal} signal
   * @returns {Promise<void>}
   */
  async #openList(id, signal) {
    const { state, actions } = bibliograph.plugins.references.api;
    const { trashed, among } = this.context.get(state.query);
    if ((trashed ? Plugin.TRASH : among ?? null) === id) {
      return;
    }
    const query = !id ? {} : id === Plugin.TRASH ? { trashed: true } : { among: id };
    if (query.among) {
      // Finds out whether there is such a list
      await this.context.request("find_items", { library: this.context.get(bibliograph.api.state.library), ...query, limit: 1 }, { signal });
    }
    if (!signal.aborted) {
      await this.context.call(actions.show, query);
    }
  }

  /**
   * @param {string|null} key
   * @returns {Promise<void>}
   */
  async #openItem(key) {
    const { state, actions } = bibliograph.plugins.references.api;
    const selection = key ? [key] : [];
    if (selection.join() !== this.context.get(state.selection).join()) {
      await this.context.call(actions.select, selection);
    }
  }

  // Helpers

  /**
   * @param {{schema: bibliograph.plugins.references.Schema.SchemaData}} info
   * @returns {Array<{type: string, label: string}>} without notes and attachments, which belong to an item
   */
  static #types({ schema }) {
    return bibliograph.plugins.references.Schema.types(schema).filter(({ type }) => schema.types[type].creators.length);
  }

  /** @returns {string[]} the types that the menu "New" shows first */
  #recentTypes() {
    const stored = this.context.get(bibliograph.plugins.preferences.api.state.values)[Plugin.RECENT_TYPES];
    const recent = Array.isArray(stored) ? stored : [];
    return [...new Set([...recent, ...Plugin.USUAL_TYPES])].slice(0, Plugin.USUAL_TYPES.length);
  }

  /**
   * @param {string} type
   */
  #rememberType(type) {
    const recent = this.#recentTypes();
    if (type !== recent[0]) {
      const types = [type, ...recent.filter(each => each !== type)].slice(0, Plugin.USUAL_TYPES.length);
      // The item is there, so a failure here does not matter
      this.context.call(bibliograph.plugins.preferences.api.actions.set, { [Plugin.RECENT_TYPES]: types }).catch(() => {});
    }
  }

  /**
   * @param {string} type
   * @param {string} label
   * @returns {qx.ui.menu.Button} creates an item of this type
   */
  #createTypeButton(type, label) {
    const button = new qx.ui.menu.Button(label);
    button.addListener("execute", () => this.#attempt(() => this.context.call(bibliograph.plugins.references.api.actions.add, type)));
    return button;
  }

  /**
   * Gives a button a new menu with all types. The button owns their entries
   *
   * @param {qx.ui.form.MenuButton|qx.ui.menu.Button} owner
   * @param {{schema: bibliograph.plugins.references.Schema.SchemaData}|null} info
   */
  #offerAllTypes(owner, info) {
    owner.getOwnedQxObjects().forEach(button => owner.removeOwnedQxObject(button));
    owner.getMenu()?.destroy();
    const menu = new qx.ui.menu.Menu();
    owner.setMenu(menu);
    for (const { type, label } of info ? Plugin.#types(info) : []) {
      const button = this.#createTypeButton(type, label);
      menu.add(button);
      owner.addOwnedQxObject(button, type);
    }
  }

  /**
   * Another plugin may move the selected items into a trash. Otherwise, they are deleted for good
   *
   * @returns {Promise<void>}
   */
  async discard() {
    const { state, actions } = bibliograph.plugins.references.api;
    if (!(await this.context.call(actions.discard, this.context.get(state.selection)))) {
      await this.confirmRemoval();
    }
  }

  /**
   * Tells what kind of library the open one is, and what the user can do with it, until the user closes the window
   *
   * @returns {Promise<void>}
   */
  async showLibraryInfo() {
    const { state } = bibliograph.api;
    const library = this.context.get(state.library);
    // An error here, for example if another system cannot be reached, is shown instead of the window
    const info = await this.context.request("library_info", { library });
    if (library !== this.context.get(state.library) || this.#hasInfo) {
      return;
    }
    const view = new bibliograph.plugins.references.LibraryInfo({
      ...info,
      name: this.context.get(state.libraries).find(({ id }) => id === library).name,
      owner: this.context.get(state.libraries).find(({ id }) => id === library).owner?.name ?? "",
      projects: this.context
        .get(state.projects)
        .filter(({ id, libraries }) => libraries.includes(library) && ![bibliograph.api.OWN, bibliograph.api.SHARED].includes(id))
        .map(({ name }) => name),
      right: this.context.get(state.right)
    });
    this.#hasInfo = true;
    this.infoButton.addOwnedQxObject(view, "window");
    const stop = () => view.cancel();
    this.context.signal.addEventListener("abort", stop);
    await view.edit();
    this.context.signal.removeEventListener("abort", stop);
    this.#hasInfo = false;
  }

  /**
   * Lets the user choose a file, and attaches it to an item
   *
   * @param {string} parent key of the item
   * @returns {Promise<string|null>} key of the attachment, or null if the user has chosen no file
   */
  async attachFile(parent) {
    const library = this.context.get(bibliograph.api.state.library);
    const input = document.createElement("input");
    input.type = "file";
    const file = await new Promise(resolve => {
      input.addEventListener("change", () => resolve(input.files[0]));
      input.addEventListener("cancel", () => resolve(null));
      input.click();
    });
    if (!file) {
      return null;
    }
    const { key } = await this.context.request("add_file", { library, key: parent, name: file.name, body: file });
    return key;
  }

  /**
   * Asks before the selected items are deleted
   *
   * @returns {Promise<void>}
   */
  async confirmRemoval() {
    const { state, actions } = bibliograph.plugins.references.api;
    const keys = this.context.get(state.selection);
    const question = keys.length === 1 ?
      this.tr("Delete this item? This cannot be undone.") :
      this.tr("Delete %1 items? This cannot be undone.", keys.length);
    // As the user sees them now, not as they are after the question
    const model = this.table.getTableModel();
    const own = this.#draft?.item;
    const versions = keys.map(key => [key, Math.max(model.getVersion(key) ?? 0, own?.key === key ? own.version : 0)]);
    if (await this.context.dialogs.confirm(question)) {
      await this.context.call(actions.remove, Object.fromEntries(versions));
    }
  }

  /**
   * @param {Record<string, unknown>} parameters
   * @param {{signal: AbortSignal}} options
   * @returns {Promise<{total: number, items: Array<Record<string, unknown>>}>}
   */
  async #find(parameters, options) {
    const { state } = bibliograph.plugins.references.api;
    const library = this.context.get(bibliograph.api.state.library);
    const info = this.context.get(state.info);
    if (!library || !info) {
      return { total: 0, items: [] };
    }
    const query = { ...this.context.get(state.query), ...parameters };
    const { total, items } = await this.context.request("find_items", { library, ...query }, options);
    const show = item => ({
      ...item,
      type: bibliograph.plugins.references.Schema.label(info.schema, "types", item.type),
      modified: item.modified.slice(0, 10)
    });
    return { total, items: items.map(show) };
  }

  /** @returns {bibliograph.plugins.references.ListView} */
  #createList() {
    const { state, actions } = bibliograph.plugins.references.api;
    const model = new bibliograph.plugins.references.TableModel({
      columns: {
        creators: this.tr("Persons"),
        title: this.tr("Title"),
        year: this.tr("Year"),
        publication: this.tr("Published in"),
        type: this.tr("Type"),
        modified: this.tr("Changed")
      },
      find: (parameters, options) => this.#find(parameters, options),
      // The table can still ask for rows when the plugin has just stopped, for example because the login page appears
      report: error => this.context.signal.aborted || this.context.dialogs.alert(error.message)
    });
    this.table = new bibliograph.plugins.references.Table(model);
    this.table.addListener("select", event => this.#attempt(() => this.context.call(actions.select, event.getData())));
    const list = new bibliograph.plugins.references.ListView(this.table);
    if (this.context.isVisitor) {
      ["add", "delete"].forEach(id => list.getQxObject(`toolbar/${id}`).exclude());
    }
    const remove = this.context.command({
      when: { keys: [state.selection, state.editable], test: ({ selection, editable }) => editable && selection.length > 0 },
      execute: () => this.discard()
    });
    list.getQxObject("toolbar/delete").setCommand(remove);
    this.table.addListener("menu", event => {
      const button = list.getQxObject("toolbar/menu");
      if (button.isVisible()) {
        button.getMenu().openAtPoint(event.getData());
      }
    });
    const problem = list.getQxObject("toolbar/status/problem");
    this.context.bind(state.problem, problem, "value");
    problem.addListener("tap", () => this.#attempt(() => this.context.call(actions.refresh)));
    model.addListener("dataChanged", () => this.#showNumber());
    return list;
  }

  /** Shows how many items there are */
  #showNumber() {
    this.list.getQxObject("toolbar/status/number").setValue(this.tr("Items: %1", this.table.getTableModel().getRowCount()));
  }

  /**
   * @param {bibliograph.plugins.references.Draft.Item} item
   * @param {(value: string) => string} [show] turns a value into the text for a question
   * @returns {bibliograph.plugins.references.Draft}
   */
  #createDraft(item, show = value => value) {
    const library = this.context.get(bibliograph.api.state.library);
    return new bibliograph.plugins.references.Draft({
      item,
      send: async change => (await this.context.request("save_items", { library, body: [change] }))[0],
      choose: (part, mine, theirs) => this.#choose(part, show(mine), show(theirs))
    });
  }

  // Notes and attachments

  /**
   * @param {"note"|"attachment"} kind
   * @param {(parent: string) => Promise<string|null>} add creates a new one for an item, and returns its key
   * @returns {bibliograph.plugins.references.ChildrenPage}
   */
  #createChildrenPage(kind, add) {
    const page = new bibliograph.plugins.references.ChildrenPage(kind);
    let isAdding = false; // Large files take a while
    page.addListener("add", async () => {
      const parent = this.#draft?.item.key;
      if (parent && !isAdding) {
        isAdding = true;
        const key = await this.#attempt(() => add(parent));
        isAdding = false;
        if (key && parent === this.#draft?.item.key) {
          page.selectNext(key);
        }
      }
    });
    page.addListener("remove", event => this.#attempt(() => this.#removeNote(event.getData())));
    page.addListener("detach", event => this.#openWindow(page, event.getData()));
    return page;
  }

  /**
   * @param {string} parent key of the item
   * @returns {Promise<string>} key of the new note, which is empty
   */
  async #addNote(parent) {
    const library = this.context.get(bibliograph.api.state.library);
    const [result] = await this.context.request("save_items", { library, body: [{ type: "note", parent }] });
    if (result.status !== "saved") {
      throw new Error(result.message);
    }
    return result.key;
  }

  /**
   * Deletes a note, after a question if there is something in it
   *
   * @param {bibliograph.plugins.references.Child} note
   * @returns {Promise<void>}
   */
  async #removeNote(note) {
    if (!note.getNote() || (await this.context.dialogs.confirm(this.tr("Delete this note? This cannot be undone.")))) {
      const { key, version } = note.getItem();
      const [result] = await this.context.request("delete_items", { library: note.getLibrary(), body: { [key]: version } });
      if (result.status !== "saved") {
        throw new Error(result.message);
      }
    }
  }

  /**
   * @param {bibliograph.plugins.references.Draft.Item} item a note or an attachment in the open library
   * @param {boolean} editable
   * @param {boolean} canSaveFile
   * @returns {bibliograph.plugins.references.Child} the same object for the same item, as long as it is shown
   */
  #getChild(item, editable, canSaveFile) {
    const library = this.context.get(bibliograph.api.state.library);
    const id = `${library}/${item.key}`;
    let child = this.#children.get(id);
    if (child) {
      child.update(item, editable, canSaveFile);
    } else {
      child = new bibliograph.plugins.references.Child({
        draft: this.#createDraft(item, bibliograph.plugins.references.NoteText.toText),
        library,
        editable,
        canSaveFile,
        save: async (draft, parts) => Boolean(await this.#attempt(() => draft.change(parts).then(() => true))),
        getAddress: (library, key) => this.context.address("open_file", { library, key }),
        readFile: (child, maxSize, signal) => this.#readFile(child, maxSize, signal),
        saveFile: (child, content, version) => this.#attempt(() => this.#saveFile(child, content, version))
      });
      this.#children.set(id, child);
    }
    return child;
  }

  /**
   * Reads the file of an attachment
   *
   * @param {bibliograph.plugins.references.Child} child
   * @param {number} maxSize in bytes. Of larger files, only the version is returned
   * @param {AbortSignal} [signal]
   * @returns {Promise<bibliograph.plugins.references.Child.FileContent>}
   */
  async #readFile(child, maxSize, signal) {
    const response = await window.fetch(await child.getFileAddress(), { cache: "no-store", signal });
    if (!response.ok) {
      const { message } = await response.json().catch(() => ({}));
      throw new Error(message ?? this.tr("The server has answered with the error %1", response.status));
    }
    // Proxies that compress the answer mark the version as weak
    const version = (response.headers.get("ETag") ?? "").replace(/^W\//, "").replaceAll("\"", "");
    if (Number(response.headers.get("Content-Length") ?? 0) > maxSize) {
      await response.body?.cancel();
      return { bytes: null, version };
    }
    const bytes = await response.arrayBuffer();
    return { bytes: bytes.byteLength > maxSize ? null : bytes, version };
  }

  /**
   * Changes the file of an attachment, after a question if somebody else has changed it too
   *
   * @param {bibliograph.plugins.references.Child} child
   * @param {Blob} content
   * @param {string} version what the user has started from
   * @returns {Promise<{version: string, isMine: boolean}>}
   */
  async #saveFile(child, content, version) {
    const target = { library: child.getLibrary(), key: child.getKey() };
    let seen = version;
    for (;;) {
      try {
        const saved = await this.context.request("replace_file", { ...target, seen, body: content });
        return { version: saved.version, isMine: true };
      } catch (error) {
        if (error.code !== "conflict") {
          throw new Error(this.tr("“%1” was not saved: %2", child.getFileName(), error.message));
        }
      }
      ({ version: seen } = await this.#readFile(child, 0));
      const question = this.tr("Somebody else has changed the file “%1” in the meantime.", child.getFileName());
      if ((await this.#chooseVersion(question)) === "theirs") {
        return { version: seen, isMine: false };
      }
    }
  }

  /**
   * Shows a note or an attachment in a browser window. It stays open when the user goes to another item.
   *
   * @param {bibliograph.plugins.references.ChildrenPage} page
   * @param {{child: bibliograph.plugins.references.Child, viewer: string|null}} shown
   */
  #openWindow(page, { child, viewer }) {
    const id = `${child.getLibrary()}/${child.getKey()}`;
    const present = this.#windows.get(id);
    if (present) {
      present.native.toFront();
      return;
    }
    const view = new bibliograph.plugins.references.ChildView(false);
    view.setViewers(this.#viewers);
    const native = new qx.ui.window.NativeWindow(child.getTitle()).set({ width: 800, height: 900 });
    native.add(view, { edge: 0 });
    native.addOwnedQxObject(view, "viewer");
    page.addOwnedQxObject(native, `window-${child.getKey()}`);
    this.#windows.set(id, { native, view });
    const showTitle = () => native.setCaption(child.getTitle());
    child.addListener("change", showTitle);
    const remove = () => {
      this.#windows.delete(id);
      child.removeListener("change", showTitle);
      view.showChild(null);
      page.removeOwnedQxObject(native);
      // Not now, because the window is still being closed
      qx.event.Timer.once(() => native.destroy(), this, 0);
    };
    view.showChild(child, { viewer: viewer ?? undefined });
    if (native.open()) {
      page.deselect(); // It is in the window now
      view.focusViewer();
      native.addListenerOnce("close", remove);
      this.context.signal.addEventListener("abort", () => native.close(), { once: true });
    } else {
      remove();
      this.#explainBlocking();
    }
  }

  /**
   * Lets the user edit the catalogues with an item
   *
   * @param {bibliograph.plugins.references.Holdings.Holding[]} holdings
   * @param {bibliograph.plugins.references.Editor.Linker} linker
   * @returns {Promise<bibliograph.plugins.references.Holdings.Holding[]|null>}
   */
  async #editHoldings(holdings, linker) {
    const dialog = new bibliograph.plugins.references.HoldingsDialog(holdings, linker);
    this.editor.addOwnedQxObject(dialog, "holdings");
    this.context.dialogs.place(dialog.getWidget()); // The editor can be in a browser window
    const stop = () => dialog.cancel();
    this.context.signal.addEventListener("abort", stop);
    const result = await dialog.edit();
    this.context.signal.removeEventListener("abort", stop);
    return result;
  }

  /** Tells what to do if the browser does not allow a new window */
  #explainBlocking() {
    this.context.dialogs.alert(this.tr("The browser has blocked the new window. Allow windows for this page, and try again."));
  }

  /**
   * Loads what browser windows show. Windows of what does not exist any more are closed.
   *
   * @param {(child: bibliograph.plugins.references.Child) => boolean} test whether it can have changed
   */
  #reloadWindows(test) {
    for (const { native, view } of this.#windows.values()) {
      const child = view.getChild();
      if (test(child)) {
        this.context
          .request("get_item", { library: child.getLibrary(), key: child.getKey() }, { signal: this.context.signal })
          .then(item => child.update(item, child.isEditable(), child.canSaveFile()))
          .catch(error => {
            if (error.code === "not_found") {
              native.close();
            }
          });
      }
    }
  }

  /**
   * @param {bibliograph.plugins.references.Draft|null} draft
   */
  #showDraft(draft) {
    const { state } = bibliograph.plugins.references.api;
    const info = this.context.get(state.info);
    if (draft && draft === this.#draft && info) {
      const isPublic = this.context.get(bibliograph.api.state.right) === "visit";
      const allowed = this.context.get(bibliograph.api.state.publicAccess)?.plugins ?? [];
      // The server does not answer the others
      const withheld = isPublic ? this.#pages.filter(({ plugin }) => !allowed.includes(plugin)).map(({ id }) => id) : [];
      this.editor.show(draft.item, info.schema, this.context.get(state.editable), withheld);
    }
  }

  /**
   * Saves what the user has changed. This continues if another item is selected meanwhile.
   *
   * @param {bibliograph.plugins.references.Draft} draft
   * @param {Record<string, {from: unknown, to: unknown}>} parts
   * @returns {Promise<void>}
   */
  async #save(draft, parts) {
    const names = Object.keys(parts);
    let problem = null;
    try {
      await draft.change(parts);
    } catch (error) {
      problem = error;
    }
    if (this.context.signal.aborted) {
      return;
    }
    const message = problem ? this.tr("Not saved: %1", problem.message) : "";
    if (draft === this.#draft) {
      this.editor.settle(names);
      if (problem) {
        this.editor.markUnsaved(names, draft.item);
      }
      this.#showDraft(draft);
      this.editor.showMessage(message, Boolean(problem));
    } else if (problem) {
      await this.context.dialogs.alert(message);
    }
  }

  /**
   * Changes the type, after a question if this loses something
   *
   * @param {bibliograph.plugins.references.Draft} draft
   * @param {string} type
   * @returns {Promise<void>}
   */
  async #convert(draft, type) {
    const { Draft, Schema, api } = bibliograph.plugins.references;
    const { schema } = this.context.get(api.state.info);
    await draft.change({}); // What the user has just entered in a field has to be saved before
    const before = draft.item;
    const { item, lost } = Schema.convert(schema, before, type);
    const names = lost.map(name => (name === "creators" ? this.tr("Persons") : Schema.label(schema, "fields", name)));
    const question = this.tr("The new type does not have these fields, so their content is lost: %1", names.join(", "));
    if (!lost.length || (await this.context.dialogs.confirm(question))) {
      await this.#save(draft, Draft.difference(before, item));
    }
    if (draft === this.#draft) {
      this.editor.showType(draft.item);
    }
  }

  /**
   * Asks which of two values to keep
   *
   * @param {string} part
   * @param {unknown} mine
   * @param {unknown} theirs
   * @returns {Promise<"mine"|"theirs">}
   */
  #choose(part, mine, theirs) {
    const { Schema, api } = bibliograph.plugins.references;
    const { schema } = this.context.get(api.state.info);
    const [kind, name] = part.split(":");
    const labels = { type: this.tr("Type"), creators: this.tr("Persons"), tags: this.tr("Tags") };
    const show = value => {
      if (kind === "creators") {
        return value.map(({ family, given }) => [family, given].filter(Boolean).join(", ")).join("; ") || "–";
      }
      if (kind === "type") {
        return Schema.label(schema, "types", value);
      }
      return [value].flat().join("; ") || "–";
    };
    const label = name ? Schema.label(schema, "fields", name) : labels[kind];
    const lines = [
      this.tr("Somebody else has changed “%1” in the meantime.", label),
      "",
      this.tr("Your version: %1", show(mine)),
      this.tr("Other version: %1", show(theirs))
    ];
    return this.#chooseVersion(lines.join("\n"));
  }

  /**
   * @param {string} question
   * @returns {Promise<"mine"|"theirs">}
   */
  #chooseVersion(question) {
    return this.context.dialogs.choose(String(question), [
      { id: "theirs", label: this.tr("Keep the other version") },
      { id: "mine", label: this.tr("Keep my version") }
    ]);
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @template T
   * @param {() => Promise<T>} run
   * @returns {Promise<T|null>} null after an error
   */
  async #attempt(run) {
    try {
      return await run();
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
      return null;
    }
  }
}
