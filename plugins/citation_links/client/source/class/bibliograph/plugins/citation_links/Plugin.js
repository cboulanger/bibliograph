/* global AbortController */
/**
 * The client side: the pages "Citing" and "Cited by" in the editor of `references`.
 *
 * @ignore(AbortController)
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.citation_links.api.state;

  static CITES = "http://purl.org/spar/cito/cites";

  /** The numbers wait so long, because users go through the table with the arrow keys */
  static DELAY = 300;

  /** @type {string|null} key of the item in the editor */
  #key = null;

  /** @type {Map<string, {page: bibliograph.plugins.citation_links.CitationsPage, setNumber: (number: number) => void}>} by ID */
  #pages = new Map();

  /** @type {AbortController|null} of the request for the numbers */
  #counting = null;

  // Interface

  /**
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget, isOffered: Function, show: Function}>}
  */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.editorPages)
  pages() {
    return [
      this.#createPage("citing", this.tr("Citing"), "list_cited", this.tr("No publications are known that this item cites.")),
      this.#createPage("cited_by", this.tr("Cited by"), "list_citing", this.tr("No items are known that cite this one."))
    ];
  }

  /**
   * @returns {Array<{id: string, predicate: string, outgoing: object, incoming: object}>}
  */
  @bibliograph.annotation.contributes(bibliograph.plugins.relations.api.points.folded)
  foldedRelations() {
    const { showPage } = bibliograph.plugins.references.api.actions;
    const link = (label, id) => ({ label, show: () => this.context.call(showPage, `citation_links-${id}`) });
    return [
      {
        id: "citation_links",
        predicate: Plugin.CITES,
        outgoing: link(this.tr("Show in “Citing”"), "citing"),
        incoming: link(this.tr("Show in “Cited by”"), "cited_by")
      }
    ];
  }

  /** Shows what other plugins contribute */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchButtons() {
    const { citingButtons, citedByButtons, referenceDetails, referenceActions } = bibliograph.plugins.citation_links.api.points;
    for (const [point, id] of [[citingButtons, "citing"], [citedByButtons, "cited_by"]]) {
      const { page } = this.#pages.get(id);
      this.context.fill(point, page, { container: page.getButtons() });
    }
    const { page } = this.#pages.get("citing");
    this.context.fill(referenceDetails, page, { container: page.getDetails() });
    this.context.fill(referenceActions, page, { container: page.getActions() });
    const { actions } = bibliograph.plugins.citation_links.api;
    page.addListener("tick", event => this.context.call(actions.tick, event.getData()));
    page.addListener("inspect", event => this.context.call(actions.showReference, event.getData()));
  }

  // Actions

  /** Loads both lists again */
  @bibliograph.annotation.handles(bibliograph.plugins.citation_links.api.actions.reload)
  reload() {
    if (this.#key) {
      this.#pages.forEach(({ page }) => Plugin.#reload(page, true));
      this.#count();
    }
  }

  /**
   * @param {number[]} ids
   * @param {{set: Function}} helpers
  */
  @bibliograph.annotation.handles(bibliograph.plugins.citation_links.api.actions.tick)
  tick(ids, { set }) {
    set({ ticked: ids });
  }

  /**
   * @param {bibliograph.plugins.citation_links.CitationsPage.Reference|null} reference
   * @param {{set: Function}} helpers
  */
  @bibliograph.annotation.handles(bibliograph.plugins.citation_links.api.actions.showReference)
  showReference(reference, { set }) {
    set({ reference });
  }

  /**
   * @param {{ticked: number[]}} state
  */
  @bibliograph.annotation.observe(bibliograph.plugins.citation_links.api.state.ticked)
  showTicked({ ticked }) {
    this.#pages.get("citing")?.page.setTicked(ticked);
  }

  // Events

  /**
   * Other items can have cited this one, got another title, or been deleted
   *
   * @param {{items: string[], many: boolean, names: boolean}} event
  */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  noticeChange({ items, many, names }) {
    if (items.length || many || names) {
      this.reload();
    }
  }

  // Helpers

  /**
   * @param {"citing"|"cited_by"} id
   * @param {string} label
   * @param {string} route
   * @param {string} empty
   * @returns {{id: string, label: string, widget: qx.ui.core.Widget, isOffered: Function, show: Function}}
  */
  #createPage(id, label, route, empty) {
    const page = new bibliograph.plugins.citation_links.CitationsPage({
      empty,
      find: (part, options) => {
        const library = this.context.get(bibliograph.api.state.library);
        return this.context.request(route, { library, key: this.#key, ...part }, options);
      },
      report: error => this.#report(error)
    });
    page.addListener("open", event => this.#open(event.getData()).catch(error => this.context.dialogs.alert(error.message)));
    const entry = { page, setNumber: () => {} };
    this.#pages.set(id, entry);
    let shown = null;
    const refresh = () => {
      page.reload(Boolean(this.#key), shown !== this.#key);
      shown = this.#key;
    };
    // While the page is hidden, nothing is loaded
    page.addListener("appear", refresh);
    return {
      id: `citation_links-${id}`,
      label,
      widget: page,
      order: id === "citing" ? 10 : 11,
      isOffered: schema => schema.statements,
      show: (item, editable, setNumber) => {
        entry.setNumber = setNumber;
        const key = item?.key ?? null;
        page.setEditable(editable);
        this.#key = key;
        if (page.isSeeable()) {
          refresh();
        }
        if (id === "citing") {
          this.#count(); // Once for both pages
        }
      }
    };
  }

  /**
   * @param {bibliograph.plugins.citation_links.CitationsPage} page
   * @param {boolean} isReady
  */
  static #reload(page, isReady) {
    if (page.isSeeable()) {
      page.reload(isReady);
    }
  }

  /**
   * Shows the length of both lists beside the names of the pages
   *
   * @returns {Promise<void>}
  */
  async #count() {
    this.#counting?.abort();
    const key = this.#key;
    if (!key) {
      return;
    }
    const { signal } = (this.#counting = new AbortController());
    await new Promise(resolve => window.setTimeout(resolve, Plugin.DELAY));
    if (signal.aborted || this.context.signal.aborted) {
      return;
    }
    try {
      const library = this.context.get(bibliograph.api.state.library);
      const numbers = await this.context.request("count", { library, key }, { signal });
      if (!signal.aborted) {
        this.#pages.forEach(({ setNumber }, id) => setNumber(numbers[id]));
      }
    } catch (error) {
      // The lists show the same problem when the user opens them
      if (!signal.aborted && !this.context.signal.aborted) {
        this.#pages.get("citing").page.debug(error.message);
      }
    }
  }

  /**
   * @param {{library: string, key: string}|{address: string}} link
   * @returns {Promise<void>}
  */
  async #open({ library, key, address }) {
    if (address) {
      window.open(address, "_blank", "noopener");
      return;
    }
    const { state, actions } = bibliograph.api;
    if (library !== this.context.get(state.library)) {
      await this.context.call(actions.openLibrary, library);
    }
    await this.context.call(bibliograph.plugins.references.api.actions.select, [key]);
  }

  /**
   * @param {Error & {code?: string}} error
  */
  #report(error) {
    // The item can have been deleted in the meantime, and the editor tells so
    if (error.code !== "not_found" && !this.context.signal.aborted) {
      this.context.dialogs.alert(error.message);
    }
  }
}
