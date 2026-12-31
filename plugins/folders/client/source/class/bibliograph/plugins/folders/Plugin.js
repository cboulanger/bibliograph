/* global AbortController */
/**
 * The client side: the projects with their libraries and folders beside the table, and what can be done with folders.
 *
 * The state `folders` and `counts` has only those of the open library. The panel also shows others, which are kept here.
 *
 * @ignore(AbortController)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.folders.api.state;

  /** @type {string|null} the open library */
  #library = null;

  /** @type {string|null} the project that the user has chosen last. The state has the one in which the library is open */
  #project = null;

  /**
   * What is known of libraries that are or were open, or that the user has expanded
   *
   * @type {Map<string, {folders: Array<{key: string, version: number, name: string, parent: string|null}>|null,
   *   counts: {total: number, folders: Record<string, number>}|null}>}
   */
  #contents = new Map();

  /** @type {Map<string, AbortController>} running requests for libraries that are not open */
  #requests = new Map();

  /** @type {Promise<boolean>} whether what the user has chosen last in a tree could be shown */
  #showing = Promise.resolve(true);

  /** @type {Array<{id: string, label: string, query: Record<string, unknown>}>} what other plugins add to the tree */
  #entries = [];

  /** @type {{accepts: () => boolean, execute: (target: object) => Promise<unknown>}|null} copies items and folders to other libraries */
  #copying = null;

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.sidebar)
  panel() {
    const { state } = bibliograph.plugins.references.api;
    this.panel = new bibliograph.plugins.folders.Panel();
    this.panel.addListener("addProject", event => {
      const { id, panel } = event.getData();
      const connect = (type, run) =>
        panel.getQxObject("tree").addListener(type, each => this.#attempt(() => run(each.getData())));
      panel.getQxObject("tree").addListener("select", each => {
        const { library, query } = each.getData();
        this.#showing = this.#attempt(() => this.#show(id, library, query));
      });
      connect("menu", place => this.#openMenu(place));
      connect("expand", library => this.#contents.get(library)?.folders ? undefined : this.#load(library));
      connect("dropItems", drop => this.#dropItems(drop));
      connect("copyItems", drop => this.#copy(drop));
      connect("copyFolder", drop => this.#copy(drop));
      connect("dropFolder", drop => this.#moveFolder(drop));
    });
    this.context.onStop(() => this.#requests.forEach(request => request.abort()));

    const editable = { keys: [state.editable], test: values => values.editable };
    const isOpen = { keys: [state.editable, state.query], test: values => values.editable && Boolean(values.query.folder) };
    const connect = (id, options) => this.panel.getQxObject(`toolbar/${id}`).setCommand(this.context.command(options));
    connect("add", { when: editable, execute: () => this.askForFolder() });
    connect("delete", { when: isOpen, execute: () => this.confirmRemoval() });
    this.panel.getQxObject("toolbar").setVisibility(this.context.isVisitor ? "excluded" : "visible");
    // The panel uses the height of the sidebar
    this.panel.setLayoutProperties({ flex: 1 });
    return [{ id: "folders", widget: this.panel, order: -10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.folders.api.points.menu)
  folderActions() {
    const { state } = bibliograph.plugins.references.api;
    const add = this.context.command({
      label: this.tr("New folder at the top"),
      when: { keys: [state.editable], test: ({ editable }) => editable },
      execute: () => this.askForFolder(true)
    });
    const rename = this.context.command({
      label: this.tr("Rename folder"),
      when: { keys: [state.editable, state.query], test: ({ editable, query }) => editable && Boolean(query.folder) },
      execute: () => this.askForName()
    });
    return [
      { id: "folders-add-top", widget: new qx.ui.menu.Button(null, null, add), order: -10 },
      { id: "folders-rename", widget: new qx.ui.menu.Button(null, null, rename), order: -10 }
    ];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.newMenu)
  newEntries() {
    const command = this.context.command({
      label: this.tr("Folder …"),
      when: { keys: [bibliograph.plugins.references.api.state.editable], test: ({ editable }) => editable },
      execute: () => this.askForFolder()
    });
    return [{ id: "folders", widget: new qx.ui.menu.Button(null, null, command), section: "other" }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  itemActions() {
    const { state } = bibliograph.plugins.references.api;
    const command = this.context.command({
      label: this.tr("Remove from folder"),
      when: {
        keys: [state.editable, state.query, state.selection],
        test: ({ editable, query, selection }) => editable && Boolean(query.folder) && selection.length > 0
      },
      execute: () => {
        const { folder } = this.context.get(state.query);
        const change = { items: this.context.get(state.selection), remove: [folder] };
        return this.context.call(bibliograph.plugins.folders.api.actions.changeMembership, change);
      }
    });
    const button = new qx.ui.menu.Button(null, null, command);
    return this.context.isVisitor ? [] : [{ id: "folders-remove-items", widget: button }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.location)
  location() {
    this.path = new qx.ui.basic.Label();
    return [{ id: "folders", widget: this.path, order: -10 }];
  }

  /**
   * @returns {Array<{id: string, order: number, part: bibliograph.AddressPart, open: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.address)
  addressParts() {
    const [project, folder] = [new bibliograph.AddressPart(), new bibliograph.AddressPart()];
    this.context.bind(bibliograph.plugins.folders.api.state.project, project, "value");
    this.context.bind(bibliograph.plugins.references.api.state.query, folder, "value", { converter: query => query.folder ?? null });
    return [
      { id: "project", order: 10, part: project, open: (id, { values }) => this.#followProject(id, values.library) },
      { id: "folder", order: 30, part: folder, open: (key, { signal, values }) => this.#followFolder(key, values, signal) }
    ];
  }

  /** Shows what other plugins contribute */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchContributions() {
    const { points } = bibliograph.plugins.folders.api;
    const menu = this.panel.getQxObject("toolbar/menu");
    this.context.fill(points.menu, menu, { container: menu.getMenu() });
    const create = this.panel.getQxObject("new-library");
    this.context.fill(bibliograph.api.points.newLibraryMenu, create, { container: create.getMenu() });
    this.context.watch(points.copying, ([first]) => {
      this.#copying = first ?? null;
    });
    let stop = () => {};
    this.context.watch(points.entries, contributions => {
      stop();
      const update = () => {
        this.#entries = contributions.flatMap(({ entries }) => entries.toArray());
        this.#showTree();
      };
      const listeners = contributions.map(({ entries }) => [entries, entries.addListener("change", update)]);
      stop = () => listeners.forEach(([entries, id]) => entries.isDisposed() || entries.removeListenerById(id));
      update();
    });
    this.context.onStop(() => stop());
  }

  /**
   * @param {{library: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{key: string, version: number, name: string, parent: string|null}>>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.folders.api.state.folders, [
    bibliograph.api.state.library,
    bibliograph.plugins.folders.api.state.revision
  ])
  loadFolders({ library }, { signal }) {
    return library ? this.context.request("list_folders", { library }, { signal }) : null;
  }

  /**
   * Counts again when the folders have been loaded or items have changed
   *
   * @param {{library: string|null, folders: Array<{key: string}>|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<{total: number, folders: Record<string, number>}>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.folders.api.state.counts, [
    bibliograph.api.state.library,
    bibliograph.plugins.folders.api.state.folders,
    bibliograph.plugins.references.api.state.revision
  ])
  countItems({ library, folders }, { signal }) {
    return library && folders ? this.context.request("count_items", { library }, { signal }) : null;
  }

  /**
   * @param {{projects: Array<{id: string, libraries: string[]}>, library: string|null}} state
   * @returns {string|null}
   */
  @bibliograph.annotation.computed(
    bibliograph.plugins.folders.api.state.project,
    [bibliograph.api.state.projects, bibliograph.api.state.library],
    { editable: true }
  )
  currentProject({ projects, library }) {
    const containing = projects.filter(project => project.libraries.includes(library));
    return (containing.find(({ id }) => id === this.#project) ?? containing[0])?.id ?? null;
  }

  /**
   * @param {{user: {may_create: boolean}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.user)
  offerNewLibrary({ user }) {
    this.panel.getQxObject("new-library").setVisibility(user?.may_create ? "visible" : "excluded");
  }

  /**
   * While folders or numbers are loaded again, the old ones stay
   *
   * @param {{library: string|null, folders: Array<{key: string}>|null, counts: {total: number}|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.api.state.projects,
    bibliograph.api.state.libraries,
    bibliograph.api.state.library,
    bibliograph.plugins.folders.api.state.project,
    bibliograph.plugins.folders.api.state.folders,
    bibliograph.plugins.folders.api.state.counts,
    bibliograph.plugins.references.api.state.query,
    bibliograph.plugins.references.api.state.editable
  )
  showLibraries({ library, folders, counts }) {
    this.#library = library;
    if (library) {
      this.#remember(library, { folders, counts });
    }
    this.#showTree();
  }

  /**
   * @param {string} library
   * @param {{folders: Array<{key: string}>|null, counts: {total: number}|null}} content null for what is not known
   */
  #remember(library, { folders, counts }) {
    const known = this.#contents.get(library);
    this.#contents.set(library, { folders: folders ?? known?.folders ?? null, counts: counts ?? known?.counts ?? null });
  }

  /**
   * Loads folders and numbers of a library that is not open. Those of the open one are in the state.
   *
   * @param {string} library
   * @returns {Promise<void>}
   */
  async #load(library) {
    this.#requests.get(library)?.abort();
    const request = new AbortController();
    const { signal } = request;
    this.#requests.set(library, request);
    try {
      const [folders, counts] = await Promise.all(
        ["list_folders", "count_items"].map(operation => this.context.request(operation, { library }, { signal }))
      );
      if (!signal.aborted && library !== this.#library) {
        this.#remember(library, { folders, counts });
        this.#showTree();
      }
    } catch (error) {
      if (!signal.aborted) {
        throw error;
      }
    } finally {
      if (this.#requests.get(library) === request) {
        this.#requests.delete(library);
      }
    }
  }

  /**
   * Shows the projects with what is known of their libraries, and where the user is
   */
  #showTree() {
    const query = this.context.get(bibliograph.plugins.references.api.state.query);
    const editable = this.context.get(bibliograph.plugins.references.api.state.editable);
    const projects = this.context.get(bibliograph.api.state.projects);
    const libraries = new Map(this.context.get(bibliograph.api.state.libraries).map(library => [library.id, library]));
    [...this.#contents.keys()].filter(id => !libraries.has(id)).forEach(id => this.#contents.delete(id));

    const folders = this.#contents.get(this.#library)?.folders ?? [];
    const names = [];
    for (let key = query.folder; key;) {
      const folder = folders.find(each => each.key === key);
      names.unshift(folder?.name);
      key = folder?.parent;
    }
    this.path.setValue(names.filter(Boolean).map(name => `› ${name}`).join(" "));

    const current = this.context.get(bibliograph.plugins.folders.api.state.project);
    this.panel.showProjects(
      projects.map(project => ({
        id: project.id,
        name: project.name,
        content: {
          libraries: project.libraries
            .filter(id => libraries.has(id))
            .map(id => ({
              id,
              name: libraries.get(id).name,
              // In the other groups, it is clear why the library is there
              owner: project.id === bibliograph.api.SHARED ? libraries.get(id).owner?.name ?? null : null,
              isShared: project.id === bibliograph.api.OWN && libraries.get(id).is_shared,
              editable: id === this.#library ? editable : ["edit", "manage"].includes(libraries.get(id).right),
              folders: null,
              counts: null,
              ...this.#contents.get(id)
            })),
          open: this.#library,
          isCurrent: project.id === current,
          query,
          entries: this.#entries,
          acceptsCopies: () => Boolean(this.#copying?.accepts())
        }
      }))
    );
  }

  /**
   * Shows what the user has chosen in the tree of a project
   *
   * @param {string} project
   * @param {string} library
   * @param {Record<string, unknown>} query
   * @returns {Promise<void>}
   */
  async #show(project, library, query) {
    await this.context.call(bibliograph.plugins.folders.api.actions.openProject, project);
    if (library !== this.#library) {
      await this.context.call(bibliograph.api.actions.openLibrary, library);
    }
    await this.context.call(bibliograph.plugins.references.api.actions.show, query);
  }

  /**
   * Follows a link to a project. If it names no library, the first one of the project is opened
   *
   * @param {string|null} id
   * @param {string|undefined} library that of the link
   * @returns {Promise<void>}
   */
  async #followProject(id, library) {
    const project = this.context.get(bibliograph.api.state.projects).find(each => each.id === id);
    // Without access to the project, the library may still be in another one
    if (!project) {
      return;
    }
    await this.context.call(bibliograph.plugins.folders.api.actions.openProject, id);
    if (!library && project.libraries.length && !project.libraries.includes(this.context.get(bibliograph.api.state.library))) {
      await this.context.call(bibliograph.api.actions.openLibrary, project.libraries[0]);
    }
  }

  /**
   * Follows a link to a folder of the open library
   *
   * @param {string|null} key null for the whole library
   * @param {{list?: string}} values the link
   * @param {AbortSignal} signal
   * @returns {Promise<void>}
   */
  async #followFolder(key, { list }, signal) {
    const { state, actions } = bibliograph.plugins.references.api;
    const query = this.context.get(state.query);
    if (key && query.folder === key) {
      return;
    }
    // Those in the state may still be loading
    const folders = key ? await this.context.request("list_folders", { library: this.#library }, { signal }) : [];
    if (signal.aborted) {
      return;
    }
    const isKnown = folders.some(folder => folder.key === key);
    if (isKnown || (!list && Object.keys(query).length)) {
      await this.context.call(actions.show, isKnown ? { folder: key } : {});
    }
    if (key && !isKnown) {
      throw new Error(this.tr("This folder does not exist any more").toString());
    }
  }

  /**
   * Opens the context menu of a library, folder or entry. It is the menu that also a button opens, so its entries concern
   * what is open, and the node has to be shown before.
   *
   * @param {{isLibrary: boolean, left: number, top: number}} place
   * @returns {Promise<void>}
   */
  async #openMenu({ isLibrary, left, top }) {
    // Everything in these menus changes something
    if (this.context.isVisitor) {
      return;
    }
    const showing = this.#showing;
    if (!(await showing) || showing !== this.#showing || this.context.signal.aborted) {
      return;
    }
    const button = isLibrary ? qx.core.Id.getQxObject("application/toolbar/library") : this.panel.getQxObject("toolbar/menu");
    button.getMenu().openAtPoint({ left, top });
  }

  /**
   * @param {{key?: string, version?: number, name?: string, parent?: string|null}} change
   * @returns {Promise<string>} the key
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.save)
  async save(change) {
    const [result] = await this.context.request("save_folders", { library: this.#library, body: [change] });
    this.#check([result]);
    return result.key;
  }

  /**
   * @param {{key: string, version: number}} folder
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.remove)
  async remove({ key, version }) {
    this.#check(await this.context.request("delete_folders", { library: this.#library, body: { [key]: version } }));
  }

  /**
   * @param {{items: string[], add?: string[], remove?: string[]}} change
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.changeMembership)
  async changeMembership(change) {
    this.#check(await this.context.request("change_membership", { library: this.#library, body: change }));
  }

  /**
   * @param {string} id
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.openProject)
  openProject(id, { set }) {
    const { projects, library } = bibliograph.api.state;
    this.#project = id;
    set({ project: this.currentProject({ projects: this.context.get(projects), library: this.context.get(library) }) });
  }

  /**
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.folders.api.actions.reload)
  async reload({ set }) {
    set({ revision: this.context.get(bibliograph.plugins.folders.api.state.revision) + 1 });
    const others = [...this.#contents.keys()].filter(library => library !== this.#library);
    await Promise.all(others.map(library => this.#load(library)));
  }

  /**
   * The state notices itself that items of the open library have changed
   *
   * @param {{library: string, folders: boolean}} event
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  async noticeChange({ library, folders }) {
    if (library !== this.#library) {
      if (this.#contents.has(library)) {
        await this.#load(library);
      }
    } else if (folders) {
      await this.context.call(bibliograph.plugins.folders.api.actions.reload);
    }
  }

  /**
   * Changes may have been missed while there was no connection
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async reloadAll() {
    await this.context.call(bibliograph.plugins.folders.api.actions.reload);
  }

  /**
   * Creates a folder in the open one
   *
   * @param {boolean} [atTop] creates it beside the uppermost folders instead
   * @returns {Promise<void>}
   */
  async askForFolder(atTop = false) {
    const name = await this.context.dialogs.prompt(this.tr("Name of the new folder"));
    if (name) {
      const { folder } = this.context.get(bibliograph.plugins.references.api.state.query);
      await this.context.call(bibliograph.plugins.folders.api.actions.save, { name, parent: (atTop ? null : folder) ?? null });
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async askForName() {
    const { key, version, name: value } = this.#openFolder();
    const name = await this.context.dialogs.prompt(this.tr("New name of the folder"), { value });
    if (name && name !== value) {
      await this.context.call(bibliograph.plugins.folders.api.actions.save, { key, version, name });
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async confirmRemoval() {
    const folder = this.#openFolder();
    const question = this.tr("Delete the folder “%1” and those in it? The items stay in the library.", folder.name);
    if (await this.context.dialogs.confirm(question)) {
      await this.context.call(bibliograph.plugins.folders.api.actions.remove, folder);
      await this.context.call(bibliograph.plugins.references.api.actions.show, {});
    }
  }

  /**
   * @returns {{key: string, version: number, name: string}}
   * @throws {Error} if somebody else has deleted the open folder
   */
  #openFolder() {
    const { folder } = this.context.get(bibliograph.plugins.references.api.state.query);
    return this.#find(folder);
  }

  /**
   * @param {string} key
   * @returns {{key: string, version: number, name: string}}
   */
  #find(key) {
    const found = this.#contents.get(this.#library)?.folders?.find(folder => folder.key === key);
    if (!found) {
      throw new Error(this.tr("This folder does not exist any more").toString());
    }
    return found;
  }

  /**
   * Puts items into a folder. They leave the open folder, unless the user has pressed Ctrl.
   *
   * @param {{items: string[], folder: string, move: boolean}} drop
   * @returns {Promise<void>}
   */
  async #dropItems({ items, folder, move }) {
    const { folder: open } = this.context.get(bibliograph.plugins.references.api.state.query);
    if (open !== folder) {
      const change = { items, add: [folder], remove: move && open ? [open] : [] };
      await this.context.call(bibliograph.plugins.folders.api.actions.changeMembership, change);
    }
  }

  /**
   * Copies items or a folder of the open library to another one
   *
   * @param {{items?: string[], sourceFolder?: string, library: string, folder: string|null}} drop
   * @returns {Promise<void>}
   */
  async #copy(drop) {
    const { library } = drop;
    await this.#copying?.execute({ ...drop, source: this.#library });
    // The number beside the library shows that something has arrived
    if (library !== this.#library && !this.#contents.get(library)?.counts) {
      await this.#load(library);
    }
  }

  /**
   * @param {{folder: string, parent: string|null}} drop
   * @returns {Promise<void>}
   */
  async #moveFolder({ folder, parent }) {
    const { version } = this.#find(folder);
    await this.context.call(bibliograph.plugins.folders.api.actions.save, { key: folder, version, parent });
  }

  /**
   * @param {Array<{status: string, message: string}>} results
   * @throws {Error} if something was not saved
   */
  #check(results) {
    const problem = results.find(({ status }) => status !== "saved");
    if (problem) {
      throw new Error(problem.message);
    }
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @param {() => Promise<unknown>} run
   * @returns {Promise<boolean>} whether there was no error
   */
  async #attempt(run) {
    try {
      await run();
      return true;
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
      return false;
    }
  }
}
