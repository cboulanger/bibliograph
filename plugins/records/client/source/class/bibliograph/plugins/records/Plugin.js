/**
 * The client side: a section on the page "Relations" of the editor, with windows to find records and to compare them, and an
 * entry in the menu of the table to find the records of many items.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.records.api.state;

  /** The server looks up no more items at once */
  static MAX_ITEMS = 1000;

  /** The predicate of the links */
  static SAME_RECORD = "http://schema.org/sameAs";

  /** @type {bibliograph.plugins.references.Draft.Item|null} the item in the editor */
  #item = null;

  #editable = false;

  /** @type {bibliograph.plugins.records.RecordsSection.RecordLink[]} */
  #records = [];

  /** @type {{files: () => Promise<Array<{prefix: string, label: string}>>}|null} knows the names of authority files */
  #linker = null;

  /** Counts the requests, because an older one can end later */
  #requests = 0;

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, show: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.relations.api.points.sections)
  sections() {
    this.section = new bibliograph.plugins.records.RecordsSection();
    this.section.addListener("find", () => this.#attempt(() => this.#find()));
    this.section.addListener("compare", event => this.#attempt(() => this.#compare(event.getData())));
    this.section.addListener("remove", event => this.#attempt(() => this.#remove(event.getData())));
    return [{ id: "records", widget: this.section, show: (item, editable) => this.#show(item, editable) }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.itemMenu)
  itemActions() {
    return [{ id: "records", widget: this.#createMenuButton(), order: 21 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.toolsMenu)
  tools() {
    return [{ id: "records", widget: this.#createMenuButton(), section: "items", order: 10 }];
  }

  /** @returns {qx.ui.menu.Button} finds records for the selected items */
  #createMenuButton() {
    const { selection, info, editable } = bibliograph.plugins.references.api.state;
    const { searching } = bibliograph.plugins.records.api.state;
    const command = this.context.command({
      label: this.tr("Find records …"),
      when: {
        keys: [selection, info, editable, searching],
        test: values =>
          values.selection.length > 0 && values.editable && Boolean(values.info?.schema.statements) && !values.searching
      },
      execute: () => this.linkSelected()
    });
    return new qx.ui.menu.Button(null, null, command);
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.status)
  status() {
    this.searchStatus = new bibliograph.plugins.records.SearchStatus();
    const { cancel } = bibliograph.plugins.records.api.actions;
    this.searchStatus.addListener("cancel", () => this.#attempt(() => this.context.call(cancel)));
    return [{ id: "records", widget: this.searchStatus }];
  }

  /**
   * @param {{searching: {done: number, total: number}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.records.api.state.searching)
  showSearching({ searching }) {
    this.searchStatus.showSearching(searching);
  }

  // Many items

  /**
   * @param {string[]} items
   * @param {{set: Function}} helpers
   * @returns {Promise<{linked: number, suggested: string[], missing: number, present: number, unsearchable: number,
   *   problems: string[]}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.records.api.actions.link)
  async link(items, { set }) {
    const library = this.context.get(bibliograph.api.state.library);
    const searching = { library, job: "", done: 0, total: 0 };
    set({ searching });
    try {
      const { job } = await this.context.request("link_items", { library, body: { items } });
      set({ searching: { ...searching, job } });
      return await this.context.waitForJob(job, ({ done, total }) =>
        set({ searching: { ...searching, job, done: done ?? 0, total: total ?? 0 } })
      );
    } finally {
      if (!this.context.signal.aborted) {
        set({ searching: null });
      }
    }
  }

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.records.api.actions.cancel)
  async cancel() {
    const job = this.context.get(bibliograph.plugins.records.api.state.searching)?.job;
    if (job) {
      this.#isCancelled = true;
      await this.context.request("core.cancel_job", { job_id: job });
    }
  }

  /** Whether the user has stopped the search */
  #isCancelled = false;

  /**
   * Looks up the selected items after a question, and tells about the result
   *
   * @returns {Promise<void>}
   */
  async linkSelected() {
    const { dialogs } = this.context;
    const caption = this.tr("Find records").toString();
    const library = this.context.get(bibliograph.api.state.library);
    const keys = this.context.get(bibliograph.plugins.references.api.state.selection);
    if (keys.length > Plugin.MAX_ITEMS) {
      await dialogs.alert(this.tr("%1 items are selected. Please select at most %2.", keys.length, Plugin.MAX_ITEMS), caption);
      return;
    }
    const databases = await this.context.request("list_ticked_databases");
    if (!databases.length) {
      await dialogs.alert(this.tr("No database is switched on. Administrators can switch on plugins such as Crossref."), caption);
      return;
    }
    const question = [
      this.tr("Look up the selected items (%1) in: %2?", keys.length, databases.map(({ label }) => label).join(", ")),
      this.tr("Identifiers, or title, author and year are sent there."),
      this.tr("Items get a link to their record if the match is certain. Nothing else is changed.")
    ];
    if (!(await dialogs.confirm(question.join(" "), caption))) {
      return;
    }
    this.#isCancelled = false;
    let result;
    try {
      result = await this.context.call(bibliograph.plugins.records.api.actions.link, keys);
    } catch (error) {
      if (this.#isCancelled) {
        return;
      }
      throw error;
    }
    const { linked, suggested, missing, present, unsearchable, problems } = result;
    const text = [
      this.tr("New links: %1.", linked),
      present && this.tr("Linked before: %1.", present),
      missing && this.tr("Not found: %1.", missing),
      unsearchable && this.tr("Without identifier, or title and author: %1.", unsearchable),
      ...problems
    ].filter(Boolean).join(" ");
    if (!suggested.length || library !== this.context.get(bibliograph.api.state.library)) {
      await dialogs.alert(text, caption);
      return;
    }
    const more = this.tr(
      "Items with records that could be right: %1. Select these items, so that you can go through them with “Find records …” on the page “Relations”?",
      suggested.length
    );
    if (await dialogs.confirm(`${text} ${more}`, caption)) {
      await this.context.call(bibliograph.plugins.references.api.actions.select, suggested);
    }
  }

  // One item

  /** Notices whether a plugin knows authority files */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchLinker() {
    this.context.watch(bibliograph.plugins.references.api.points.names, ([linker]) => (this.#linker = linker ?? null));
  }

  /**
   * @param {bibliograph.plugins.references.Draft.Item} item
   * @param {boolean} editable
   * @returns {Promise<bibliograph.plugins.references.Statements.Statement[]>} the links that the section shows
   */
  async #show(item, editable) {
    const number = ++this.#requests;
    if (item.key !== this.#item?.key) {
      this.section.clear();
    }
    this.#item = item;
    this.#editable = editable;
    const content = await this.context.request("list_records", this.#address(item), { signal: this.context.signal });
    if (number === this.#requests && !this.context.signal.aborted) {
      this.#records = content.records;
      this.section.showRecords(content, editable);
    }
    const addresses = content.records.map(({ address }) => address);
    return item.statements.filter(statement => Plugin.#isLink(statement) && addresses.includes(statement.object));
  }

  /**
   * Asks all databases, and stores the links that the user chooses
   *
   * @returns {Promise<void>}
   */
  async #find() {
    const item = this.#item;
    const linked = this.#records.map(({ address }) => address);
    const databases = await this.context.request("list_databases");
    if (!databases.length) {
      await this.context.dialogs.alert(this.tr("No database is switched on. Administrators can switch on plugins such as Crossref."));
      return;
    }
    const chosen = await this.#ask(new bibliograph.plugins.records.FindWindow(databases), "records-find", (dialog, isOpen) =>
      databases.forEach(async database => {
        try {
          const found = await this.context.request("find_records", { ...this.#address(item), database: database.id });
          if (isOpen()) {
            dialog.showFound(database, found.filter(({ address }) => !linked.includes(address)));
          }
        } catch (error) {
          if (isOpen()) {
            dialog.showProblem(database, error.message);
          }
        }
      })
    );
    if (chosen?.length) {
      const link = { id: "", subject: "", predicate: Plugin.SAME_RECORD, kind: "iri", datatype: "", language: "", qualifiers: [] };
      const added = chosen.map(object => ({ ...link, object }));
      await this.#save(item, { statements: { from: item.statements, to: [...item.statements, ...added] } });
    }
  }

  /**
   * Fetches a record, and changes what the user wants to take over
   *
   * @param {bibliograph.plugins.records.RecordsSection.RecordLink} record
   * @returns {Promise<void>}
   */
  async #compare({ address, database }) {
    const item = this.#item;
    const { schema } = this.context.get(bibliograph.plugins.references.api.state.info);
    const chosen = await this.#ask(new bibliograph.plugins.records.CompareWindow(database.label), "records-compare", async (dialog, isOpen) => {
      try {
        const [comparison, files] = await Promise.all([
          this.context.request("compare_record", { ...this.#address(item), address }),
          this.#linker?.files() ?? []
        ]);
        if (isOpen()) {
          dialog.showComparison(comparison, item, schema, files, this.#editable);
        }
      } catch (error) {
        if (isOpen()) {
          dialog.showMessage([error.message], true);
        }
      }
    });
    if (chosen?.length) {
      // If two lines concern the same part, the last one contains the other
      const parts = Object.entries(Object.assign({}, ...chosen));
      await this.#save(item, Object.fromEntries(parts.map(([part, { before, after }]) => [part, { from: before, to: after }])));
    }
  }

  /**
   * @param {bibliograph.plugins.records.RecordsSection.RecordLink} record
   * @returns {Promise<void>}
   */
  async #remove({ address }) {
    const { statements } = this.#item;
    const to = statements.filter(statement => !(Plugin.#isLink(statement) && statement.object === address));
    await this.#save(this.#item, { statements: { from: statements, to } });
  }

  // Helpers

  /**
   * @param {bibliograph.plugins.references.Statements.Statement} statement
   * @returns {boolean} whether it links the item with a record
   */
  static #isLink({ predicate, kind, subject }) {
    return predicate === Plugin.SAME_RECORD && kind === "iri" && !subject;
  }

  /**
   * @param {{key: string}} item
   * @returns {{library: string, key: string}} the parameters of the routes
   */
  #address({ key }) {
    return { library: this.context.get(bibliograph.api.state.library), key };
  }

  /**
   * @param {{key: string}} item
   * @param {Record<string, {from: unknown, to: unknown}>} parts
   * @returns {Promise<void>}
   */
  async #save({ key }, parts) {
    await this.context.call(bibliograph.plugins.references.api.actions.edit, { key, parts });
  }

  /**
   * Opens a window, and removes it when the user has decided
   *
   * @param {bibliograph.plugins.records.ChoiceWindow} dialog
   * @param {string} id
   * @param {(dialog: bibliograph.plugins.records.ChoiceWindow, isOpen: () => boolean) => unknown} fill starts to load the content
   * @returns {Promise<unknown[]|null>}
   */
  async #ask(dialog, id, fill) {
    const page = qx.core.Id.getQxObject("application/workspace/references");
    page.addOwnedQxObject(dialog, id);
    const stop = () => dialog.close();
    this.context.signal.addEventListener("abort", stop);
    let isOpen = true;
    try {
      const answer = dialog.ask();
      fill(dialog, () => isOpen);
      return await answer;
    } finally {
      isOpen = false;
      this.context.signal.removeEventListener("abort", stop);
      page.removeOwnedQxObject(dialog);
      dialog.destroy();
    }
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
