/* global AbortController */
/**
 * The client side: the page "Locations" in the editor of `references`.
 *
 * @ignore(AbortController)
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static SAME_AS = "http://www.w3.org/2002/07/owl#sameAs";

  /** @type {string|null} key of the item in the editor */
  #key = null;

  /** @type {AbortController|null} of the present request */
  #loading = null;

  /**
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget, order: number, isOffered: Function, show: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.editorPages)
  pages() {
    this.page = new bibliograph.plugins.locations.LocationsPage();
    this.page.addListener("appear", () => this.#load());
    this.page.addListener("open", event => this.#open(event.getData()));
    return [
      {
        id: "locations",
        label: this.tr("Locations"),
        widget: this.page,
        order: 20,
        isOffered: () => true, // Folders exist without relations too
        show: item => this.#show(item)
      }
    ];
  }

  /**
   * @returns {Array<{id: string, predicate: string, outgoing: object, incoming: object}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.relations.api.points.folded)
  foldedRelations() {
    const { showPage } = bibliograph.plugins.references.api.actions;
    const link = { label: this.tr("Show in “Locations”"), show: () => this.context.call(showPage, "locations") };
    return [{ id: "locations", predicate: Plugin.SAME_AS, outgoing: link, incoming: link }];
  }

  /**
   * @param {{library: string|null, query: Record<string, unknown>}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.library, bibliograph.plugins.references.api.state.query)
  showPlace({ library, query }) {
    this.page.setCurrent(library, query);
  }

  /**
   * Items can have got copies or other folders, and folders another name, in all libraries
   *
   * @param {{items: string[], many: boolean, folders: boolean, names: boolean}} event
   */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  noticeChange({ items, many, folders, names }) {
    if (items.length || many || folders || names) {
      this.#load();
    }
  }

  /** Changes may have been missed while there was no connection */
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  reload() {
    this.#load();
  }

  /**
   * @param {{key: string}|null} item
   */
  #show(item) {
    const key = item?.key ?? null;
    if (key !== this.#key) {
      this.#key = key;
      this.page.clear();
    }
    this.#load();
  }

  /**
   * Loads what the page shows. Nothing happens while it is hidden
   *
   * @returns {Promise<void>}
   */
  async #load() {
    this.#loading?.abort();
    const key = this.#key;
    if (!key || !this.page.isSeeable()) {
      return;
    }
    const { signal } = (this.#loading = new AbortController());
    const library = this.context.get(bibliograph.api.state.library);
    try {
      const locations = await this.context.request("list_locations", { library, key }, { signal });
      if (!signal.aborted && !this.context.signal.aborted) {
        this.page.showLocations(locations, (id, name) => this.#nameOf(id, name));
      }
    } catch (error) {
      // The item can have been deleted in the meantime, and the editor tells so
      if (error.code !== "not_found" && !signal.aborted && !this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }

  /**
   * @param {string} id
   * @param {string} name
   * @returns {string} the name of a library, with its projects if another one has the same name
   */
  #nameOf(id, name) {
    if (this.context.get(bibliograph.api.state.libraries).filter(library => library.name === name).length < 2) {
      return name;
    }
    const projects = this.context.get(bibliograph.api.state.projects).filter(({ libraries }) => libraries.includes(id));
    return projects.length ? `${name} (${projects.map(project => project.name).join(", ")})` : name;
  }

  /**
   * Opens a library or folder with the item
   *
   * @param {bibliograph.plugins.locations.LocationsPage.Place} place
   * @returns {Promise<void>}
   */
  async #open({ library, key, query }) {
    const { state, actions } = bibliograph.api;
    const { show, select } = bibliograph.plugins.references.api.actions;
    try {
      // Another library shows all its items, and another folder starts without a selection
      if (library !== this.context.get(state.library)) {
        await this.context.call(actions.openLibrary, library);
      }
      await this.context.call(show, query);
      if (key) {
        await this.context.call(select, [key]);
      }
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
