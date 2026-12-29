/* global AbortController */
/**
 * The client side: the page "Duplicates" in the editor of `references`.
 *
 * @ignore(AbortController)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** The search waits so long, because users go through the table with the arrow keys, and changes often come in rapid succession */
  static DELAY = 300;

  /** ID of the page that shows how items are connected, if the plugin `locations` is on */
  static LOCATIONS = "locations";

  /** @type {string|null} key of the item in the editor */
  #key = null;

  /** @type {AbortController|null} of the present request */
  #loading = null;

  /** @type {(number: number) => void} */
  #setNumber = () => {};

  /**
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget, order: number, isOffered: Function, show: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.editorPages)
  pages() {
    this.page = new bibliograph.plugins.duplicates.DuplicatesPage();
    this.page.addListener("open", event => this.#open(event.getData()));
    this.page.addListener("mark", event => this.#mark(event.getData()));
    return [
      {
        id: "duplicates",
        label: this.tr("Duplicates"),
        widget: this.page,
        order: 30,
        isOffered: () => true,
        show: (item, editable, setNumber) => this.#show(item, setNumber)
      }
    ];
  }

  /**
   * Items in all libraries can have become similar, or not
   *
   * @param {{items: string[], many: boolean}} event
   */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  noticeChange({ items, many }) {
    if (items.length || many) {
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
   * @param {(number: number) => void} setNumber
   */
  #show(item, setNumber) {
    this.#setNumber = setNumber;
    const key = item?.key ?? null;
    if (key !== this.#key) {
      this.#key = key;
      this.page.clear();
      if (key) {
        this.page.showMessage(this.tr("Searching …"));
      }
    }
    this.#load();
  }

  /**
   * Searches also while the page is hidden, because its label shows the number
   *
   * @returns {Promise<void>}
   */
  async #load() {
    this.#loading?.abort();
    const key = this.#key;
    if (!key) {
      return;
    }
    const { signal } = (this.#loading = new AbortController());
    const isOver = () => signal.aborted || this.context.signal.aborted;
    await new Promise(resolve => window.setTimeout(resolve, bibliograph.plugins.duplicates.Plugin.DELAY));
    if (isOver()) {
      return;
    }
    const { state } = bibliograph.api;
    try {
      const duplicates = await this.context.request("list_duplicates", { library: this.context.get(state.library), key }, { signal });
      if (isOver()) {
        return;
      }
      const known = { libraries: this.context.get(state.libraries), projects: this.context.get(state.projects) };
      this.page.showDuplicates(duplicates, {
        nameOf: (id, name) => bibliograph.api.nameOfLibrary(known, id, name),
        linkedPlace: this.#linkedPlace()
      });
      this.#setNumber(duplicates.entries.filter(({ group }) => ["probable", "possible"].includes(group)).length);
    } catch (error) {
      if (!isOver()) {
        this.page.showMessage(error.message);
        this.#setNumber(0);
      }
    }
  }

  /**
   * @returns {{label: string, show: () => unknown}|null} the page that shows how items are connected
   */
  #linkedPlace() {
    const { points, actions } = bibliograph.plugins.references.api;
    const { LOCATIONS } = bibliograph.plugins.duplicates.Plugin;
    const page = this.context.collect(points.editorPages).find(({ id }) => id === LOCATIONS);
    return page ? { label: this.tr("Show in “%1”", page.label), show: () => this.context.call(actions.showPage, LOCATIONS) } : null;
  }

  /**
   * @param {{items: bibliograph.plugins.duplicates.DuplicatesPage.Target[], areDifferent: boolean}} decision
   * @returns {Promise<void>}
   */
  async #mark({ items, areDifferent }) {
    const body = { items: items.map(({ library, key }) => ({ library, key })), are_different: areDifferent };
    try {
      // The event about the change loads the list again
      await this.context.request("mark_difference", { library: this.context.get(bibliograph.api.state.library), key: this.#key, body });
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }

  /**
   * Shows an item in the table and in the editor
   *
   * @param {bibliograph.plugins.duplicates.DuplicatesPage.Target} item
   * @returns {Promise<void>}
   */
  async #open({ library, key }) {
    const { state, actions } = bibliograph.api;
    const { select } = bibliograph.plugins.references.api.actions;
    try {
      if (library !== this.context.get(state.library)) {
        await this.context.call(actions.openLibrary, library);
      }
      await this.context.call(select, [key]);
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
