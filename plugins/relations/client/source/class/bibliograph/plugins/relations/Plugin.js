/**
 * The client side: the page "Relations" in the editor of `references`.
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** @type {bibliograph.plugins.references.Draft.Item|null} the item in the editor */
  #item = null;

  /** @type {bibliograph.plugins.references.Draft.Item|null} the version whose relations the page shows. `#item` can be newer */
  #shown = null;

  #editable = false;

  /** @type {bibliograph.plugins.relations.RelationsPage.Links|null} what is at the other ends */
  #links = null;

  /** Counts the requests, because an older one can end later */
  #requests = 0;

  /** @type {Promise<bibliograph.plugins.relations.Vocabulary>|null} */
  #vocabulary = null;

  /** @type {Array<{show: (item: object, editable: boolean) => Promise<object[]>}>} parts of the page that other plugins contribute */
  #sections = [];

  /** @type {{edit: Function}|null} lets users choose entries of authority files */
  #linker = null;

  /**
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget, isOffered: Function, show: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.editorPages)
  pages() {
    this.page = new bibliograph.plugins.relations.RelationsPage();
    this.page.addListener("appear", () => this.#load());
    this.page.addListener("add", event => this.#attempt(() => this.#add(event.getData())));
    this.page.addListener("edit", event => this.#attempt(() => this.#edit(event.getData())));
    this.page.addListener("remove", event => this.#attempt(() => this.#replace(event.getData(), [])));
    this.page.addListener("fold", () => this.#load());
    this.page.addListener("open", event => this.#attempt(() => this.#open(event.getData())));
    return [
      {
        id: "relations",
        label: this.tr("Relations"),
        widget: this.page,
        isOffered: schema => schema.statements,
        show: (item, editable) => this.#show(item, editable)
      }
    ];
  }

  /** Shows the buttons of other plugins */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchButtons() {
    this.context.fill(bibliograph.plugins.relations.api.points.buttons, this.page, { container: this.page.getButtons() });
  }

  /** Shows the sections of other plugins */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchSections() {
    const { sections } = bibliograph.plugins.relations.api.points;
    this.context.fill(sections, this.page, { container: this.page.getSections() });
    this.context.watch(sections, contributions => {
      this.#sections = contributions;
      this.#load();
    });
  }

  /** Folds the kinds of relations that other plugins show elsewhere */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchFolded() {
    this.context.watch(bibliograph.plugins.relations.api.points.folded, contributions => {
      this.page.setFolded(contributions);
      this.#load();
    });
  }

  /** Notices whether a plugin lets users link names */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchLinker() {
    this.context.watch(bibliograph.plugins.references.api.points.names, ([linker]) => (this.#linker = linker ?? null));
  }

  /**
   * Other items can get relations with this one, another title, or be deleted
   *
   * @param {{items: string[], many: boolean, names: boolean}} event
   */
  @bibliograph.annotation.on(bibliograph.plugins.references.api.events.changed)
  noticeChange({ items, many, names }) {
    if (items.length || many || names) {
      this.#load();
    }
  }

  // Showing

  /**
   * @param {bibliograph.plugins.references.Draft.Item|null} item
   * @param {boolean} editable
   */
  #show(item, editable) {
    if (item?.key !== this.#item?.key) {
      this.#links = null;
    }
    this.#item = item;
    this.#editable = editable;
    if (item) {
      this.#load();
    } else {
      this.#requests++;
      this.page.clear();
    }
  }

  /**
   * Shows the item, and loads what is at the other ends of its relations. Nothing happens while the page is hidden
   *
   * @returns {Promise<void>}
   */
  async #load() {
    if (!this.#item || !this.page.isSeeable()) {
      return;
    }
    const number = ++this.#requests;
    const { key } = this.#item;
    const library = this.context.get(bibliograph.api.state.library);
    const [vocabulary, ...shown] = await Promise.all([this.#getVocabulary(), ...this.#sections.map(section => this.#showSection(section))]);
    const elsewhere = new Set(shown.flat());
    const refresh = () => {
      if (number === this.#requests && !this.context.signal.aborted) {
        this.#shown = this.#item;
        const statements = this.#item.statements.filter(statement => !elsewhere.has(statement));
        this.page.showItem(key, statements, this.#links, vocabulary, this.#editable);
      }
    };
    refresh();
    try {
      const links = await this.context.request("describe_links", { library, key, closed: this.page.getClosed() }, { signal: this.context.signal });
      if (number === this.#requests) {
        this.#links = links;
      }
    } catch (error) {
      // The item can have been deleted in the meantime, and the editor tells so
      if (error.code !== "not_found" && number === this.#requests && !this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
      return;
    }
    refresh();
  }

  /**
   * @param {{show: (item: object, editable: boolean) => Promise<object[]>}} section
   * @returns {Promise<object[]>} the statements that the section shows. If it fails, the list shows all of them
   */
  async #showSection(section) {
    try {
      return await section.show(this.#item, this.#editable);
    } catch (error) {
      if (!this.context.signal.aborted) {
        this.page.error(error.message, error);
      }
      return [];
    }
  }

  /** @returns {Promise<bibliograph.plugins.relations.Vocabulary>} */
  #getVocabulary() {
    const load = async () => {
      const vocabularies = await this.context.request("list_vocabularies");
      return new bibliograph.plugins.relations.Vocabulary(vocabularies, qx.locale.Manager.getInstance().getLanguage());
    };
    this.#vocabulary ??= load().catch(error => {
      this.#vocabulary = null;
      throw error;
    });
    return this.#vocabulary;
  }

  // Changes

  /**
   * @param {string[]} keys items of the open library that the user has dropped here
   * @returns {Promise<void>}
   */
  async #add(keys) {
    const item = this.#item;
    const library = this.context.get(bibliograph.api.state.library);
    const items = keys.length ? await this.context.request("find_items", { library, keys: keys.slice(0, 100) }) : [];
    const added = await this.#ask(null, items);
    if (added) {
      await this.#save(item, [...item.statements, ...added]);
    }
  }

  /**
   * @param {bibliograph.plugins.references.Statements.Statement} statement
   * @returns {Promise<void>}
   */
  async #edit(statement) {
    const item = this.#shown; // A newer version can arrive while the window is open
    const changed = await this.#ask(statement, []);
    if (changed) {
      await this.#replace(statement, changed, item);
    }
  }

  /**
   * @param {bibliograph.plugins.references.Statements.Statement} statement one of those that the page shows
   * @param {bibliograph.plugins.references.Statements.Statement[]} others what takes its place
   * @param {bibliograph.plugins.references.Draft.Item} [item] the version that contains the statement
   * @returns {Promise<void>}
   */
  async #replace(statement, others, item = this.#shown) {
    await this.#save(item, item.statements.flatMap(each => (each === statement ? others : [each])));
  }

  /**
   * @param {bibliograph.plugins.references.Draft.Item} item as the user has seen it
   * @param {bibliograph.plugins.references.Statements.Statement[]} statements
   * @returns {Promise<void>}
   */
  async #save({ key, statements: from }, statements) {
    const { actions } = bibliograph.plugins.references.api;
    await this.context.call(actions.edit, { key, parts: { statements: { from, to: statements } } });
  }

  /**
   * The name of the item to which a relation leads. The page shows a relation before it knows the names
   *
   * @param {bibliograph.plugins.references.Statements.Statement|null} statement
   * @returns {Promise<string>} empty if there is none
   */
  async #nameOfTarget(statement) {
    const known = this.#links?.items[statement?.object];
    if (statement?.kind !== "item" || known) {
      return known?.label ?? "";
    }
    const [key, library = this.context.get(bibliograph.api.state.library)] = statement.object.split("/").reverse();
    try {
      const [target] = await this.context.request("find_items", { library, keys: [key] });
      return target?.label ?? "";
    } catch {
      return ""; // The library may be closed to the user. The window then shows the key
    }
  }

  /**
   * Opens the window for a relation
   *
   * @param {bibliograph.plugins.references.Statements.Statement|null} statement
   * @param {bibliograph.plugins.relations.RelationWindow.Choice[]} items
   * @returns {Promise<bibliograph.plugins.references.Statements.Statement[]|null>}
   */
  async #ask(statement, items) {
    const { state } = bibliograph.api;
    const { info } = bibliograph.plugins.references.api.state;
    const linker = this.context.get(info)?.schema.identifiers ? this.#linker : null;
    const relation = new bibliograph.plugins.relations.RelationWindow({
      statement,
      items,
      item: this.#item.key,
      library: this.context.get(state.library),
      libraries: this.context.get(state.libraries),
      name: await this.#nameOfTarget(statement),
      vocabulary: await this.#getVocabulary(),
      find: (library, text) => this.context.request("find_items", { library, text }),
      findEntry: linker && (kind => linker.edit({ printed: [""], kind, pids: [], editable: true }))
    });
    const page = qx.core.Id.getQxObject("application/workspace/references");
    page.addOwnedQxObject(relation, "relation");
    this.context.dialogs.place(relation); // The page can be in a browser window
    const stop = () => relation.close();
    this.context.signal.addEventListener("abort", stop);
    try {
      return await relation.ask();
    } finally {
      this.context.signal.removeEventListener("abort", stop);
      page.removeOwnedQxObject(relation);
      relation.destroy();
    }
  }

  /**
   * Shows the item at the other end in the editor
   *
   * @param {bibliograph.plugins.relations.RelationsPage.Target} target
   * @returns {Promise<void>}
   */
  async #open({ library, key }) {
    const { state, actions } = bibliograph.api;
    if (library !== this.context.get(state.library)) {
      await this.context.call(actions.openLibrary, library);
    }
    await this.context.call(bibliograph.plugins.references.api.actions.select, [key]);
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @param {() => Promise<unknown>} run
   * @returns {Promise<void>}
   */
  async #attempt(run) {
    try {
      await run();
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
