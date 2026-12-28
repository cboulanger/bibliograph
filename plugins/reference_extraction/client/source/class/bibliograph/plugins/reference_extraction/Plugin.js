/**
 * The client side: extracts references from PDFs, and adds them to the library. The page "Citing" of `citation_links` lists them.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.reference_extraction.api.state;

  /** @type {{library: string, key: string}|null} the item in the editor */
  #item = null;

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.citation_links.api.points.citingButtons)
  buttons() {
    const { actions } = bibliograph.plugins.reference_extraction.api;
    this.button = new bibliograph.plugins.reference_extraction.ExtractButton();
    this.button.addListener("extract", event => this.#attempt(() => this.start(event.getData())));
    this.button.addListener("cancel", () => this.#attempt(() => this.context.call(actions.cancel)));
    return [{ id: "reference_extraction", widget: this.button, order: -10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.citation_links.api.points.referenceDetails)
  details() {
    const { actions } = bibliograph.plugins.reference_extraction.api;
    const { reference } = bibliograph.plugins.citation_links.api.state;
    this.detailsPane = new bibliograph.plugins.reference_extraction.Details();
    this.detailsPane.addListener("decide", event => {
      const { id, key } = this.context.get(reference);
      this.#attempt(() => this.context.call(actions.decide, { reference: id, key, is_same: event.getData() }));
    });
    this.detailsPane.addListener("remove", () =>
      this.#attempt(() => this.context.call(actions.remove, [this.context.get(reference).id]))
    );
    const record = this.detailsPane.getQxObject("record");
    const act = (action, prepare) => event =>
      this.#attempt(() => this.context.call(action, prepare(this.context.get(reference).id, event)));
    record.addListener("choose", act(actions.chooseRecord, (id, event) => ({ reference: id, address: event.getData() })));
    record.addListener("undo", act(actions.undoRecord, id => id));
    record.addListener("searchAgain", () => this.#attempt(() => this.findRecords({ reference: this.context.get(reference).id })));
    return [{ id: "reference_extraction-details", widget: this.detailsPane }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.citation_links.api.points.referenceActions)
  footer() {
    const { ticked } = bibliograph.plugins.citation_links.api.state;
    const { editable } = bibliograph.plugins.references.api.state;
    const add = this.context.command({
      when: { keys: [ticked, editable], test: values => values.editable && values.ticked.length > 0 },
      execute: () => this.addTicked()
    });
    this.actionBar = new bibliograph.plugins.reference_extraction.Actions(add);
    const { cancelSearch } = bibliograph.plugins.reference_extraction.api.actions;
    this.actionBar.addListener("search", () => this.#attempt(() => this.findRecords()));
    this.actionBar.addListener("cancel", () => this.#attempt(() => this.context.call(cancelSearch)));
    return [{ id: "reference_extraction-actions", widget: this.actionBar }];
  }

  // State

  /**
   * @param {{library: string|null, editable: boolean}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<bibliograph.plugins.reference_extraction.ExtractButton.Service[]>|Array<never>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.reference_extraction.api.state.services, [
    bibliograph.api.state.library,
    bibliograph.plugins.references.api.state.editable,
    bibliograph.plugins.reference_extraction.api.state.revision
  ])
  loadServices({ library, editable }, { signal }) {
    return library && editable ? this.context.request("list_services", { library }, { signal }) : [];
  }

  /**
   * @param {{library: string|null, editable: boolean}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Array<{id: string, label: string}>>|Array<never>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.reference_extraction.api.state.databases, [
    bibliograph.api.state.library,
    bibliograph.plugins.references.api.state.editable,
    bibliograph.plugins.reference_extraction.api.state.revision
  ])
  loadDatabases({ library, editable }, { signal }) {
    return library && editable ? this.context.request("list_databases", { library }, { signal }) : [];
  }

  /**
   * @param {{databases: Array<{id: string, label: string}>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.reference_extraction.api.state.databases)
  showDatabases({ databases }) {
    this.actionBar.showDatabases(databases.map(({ label }) => label));
  }

  /**
   * @param {{searching: {done: number, total: number}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.reference_extraction.api.state.searching)
  showSearching({ searching }) {
    this.actionBar.showSearching(searching);
    this.detailsPane.getQxObject("record").getQxObject("again").setEnabled(!searching);
  }

  /**
   * @param {{services: bibliograph.plugins.reference_extraction.ExtractButton.Service[],
   *   children: {item: string, list: Array<{key: string, fields: Record<string, string>}>}|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.reference_extraction.api.state.services,
    bibliograph.plugins.references.api.state.children
  )
  showServices({ services, children }) {
    const pdfs = (children?.list ?? []).filter(({ fields }) => (fields.filename ?? "").toLowerCase().endsWith(".pdf"));
    this.button.showServices(services, pdfs.map(({ key, fields }) => ({ key, name: fields.title || fields.filename })));
  }

  /**
   * @param {{running: {done: number, total: number, title: string}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.reference_extraction.api.state.running)
  showRunning({ running }) {
    this.button.showRunning(running);
  }

  /**
   * @param {{ticked: number[]}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.citation_links.api.state.ticked)
  showNumber({ ticked }) {
    this.actionBar.showNumber(ticked.length);
  }

  /**
   * What has happened to another item is of no interest any more
   *
   * @param {{item: {key: string}|null, library: string|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.references.api.state.item, bibliograph.api.state.library)
  noticeItem({ item, library }) {
    if (item && (item.key !== this.#item?.key || library !== this.#item?.library)) {
      this.#item = { library, key: item.key };
      this.actionBar.showMessage("");
    }
  }

  /**
   * @param {{reference: bibliograph.plugins.citation_links.CitationsPage.Reference|null, editable: boolean,
   *   databases: Array<{id: string, label: string}>}} state
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.citation_links.api.state.reference,
    bibliograph.plugins.references.api.state.editable,
    bibliograph.plugins.reference_extraction.api.state.databases
  )
  async showReference({ reference, editable, databases }) {
    if (!reference) {
      return;
    }
    this.detailsPane.showReference(reference, editable);
    const record = this.detailsPane.getQxObject("record");
    record.showReference(reference, editable, databases.length > 0);
    const isShown = () => this.context.get(bibliograph.plugins.citation_links.api.state.reference) === reference;
    if (reference.record === "suggested") {
      const suggestions = await this.context.request("list_suggestions", { ...this.#item, reference: reference.id });
      if (isShown()) {
        record.showSuggestions(suggestions);
      }
    }
    if (reference.state === "similar") {
      const library = this.context.get(bibliograph.api.state.library);
      const label = await this.context.request("describe_item", { library, key: reference.key });
      if (isShown()) {
        this.detailsPane.showSimilar(label);
      }
    }
  }

  // Events

  /**
   * @param {{library: string}} event
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.reference_extraction.api.events.changed)
  async noticeChange({ library }) {
    if (library === this.context.get(bibliograph.api.state.library)) {
      await this.context.call(bibliograph.plugins.citation_links.api.actions.reload);
    }
  }

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.reference_extraction.api.events.servicesChanged)
  @bibliograph.annotation.on(bibliograph.api.events.pluginsChanged)
  async noticeServices() {
    await this.context.call(bibliograph.plugins.reference_extraction.api.actions.reload);
  }

  /**
   * The session has the list of libraries
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.reference_extraction.api.events.libraryCreated)
  async noticeLibrary() {
    await this.context.call(bibliograph.api.actions.login);
  }

  // Actions

  /**
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.reload)
  reload({ set }) {
    set({ revision: this.context.get(bibliograph.plugins.reference_extraction.api.state.revision) + 1 });
  }

  /**
   * @param {{service: string, attachment?: string, file?: File}} wanted
   * @param {{set: Function}} helpers
   * @returns {Promise<{found: number, new: number, left_out: number, problems: string[], search: string}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.extract)
  async extract({ service, attachment, file }, { set }) {
    const { library, key } = this.#item;
    const running = { library, item: key, title: file?.name ?? "", job: "", done: 0, total: 0 };
    set({ running });
    try {
      const { job } = await (file ?
        this.context.request("extract_from_file", { library, key, service, name: file.name, body: file }) :
        this.context.request("extract", { library, key, body: { service, attachment } }));
      set({ running: { ...running, job } });
      return await this.context.waitForJob(job, ({ done, total }) =>
        set({ running: { ...running, job, done: done ?? 0, total: total ?? 0 } })
      );
    } finally {
      if (!this.context.signal.aborted) {
        set({ running: null });
      }
    }
  }

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.cancel)
  async cancel() {
    const job = this.context.get(bibliograph.plugins.reference_extraction.api.state.running)?.job;
    if (job) {
      this.#cancelled = job;
      await this.context.request("core.cancel_job", { job_id: job });
    }
  }

  /**
   * @param {{reference?: number, job?: string}} wanted
   * @param {{set: Function}} helpers
   * @returns {Promise<{searched: number, found: number, suggested: number, missing: number, problems: string[]}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.findRecords)
  async findRecordsInDatabases({ reference = null, job: started }, { set }) {
    const { library, key } = this.#item;
    const searching = { library, item: key, job: started ?? "", done: 0, total: 0 };
    set({ searching });
    try {
      const { job } = started ?
        { job: started } :
        await this.context.request("find_records", { library, key, body: { reference } });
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
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.cancelSearch)
  async cancelSearch() {
    const job = this.context.get(bibliograph.plugins.reference_extraction.api.state.searching)?.job;
    if (job) {
      this.#cancelled = job;
      await this.context.request("core.cancel_job", { job_id: job });
    }
  }

  /**
   * @param {{reference: number, address: string}} decision
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.chooseRecord)
  async chooseRecord(decision) {
    await this.context.request("choose_record", { ...this.#item, body: decision });
  }

  /**
   * @param {number} reference
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.undoRecord)
  async undoRecord(reference) {
    await this.context.request("undo_record", { ...this.#item, body: { reference } });
  }

  /** ID of the job that the user has cancelled */
  #cancelled = "";

  /**
   * @param {number[]} references
   * @returns {Promise<{items: string[], relations: number, problems: string[]}>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.add)
  async add(references) {
    const { folder = null } = this.context.get(bibliograph.plugins.references.api.state.query);
    return this.context.request("add_references", { ...this.#item, body: { references, folder } });
  }

  /**
   * @param {{reference: number, key: string, is_same: boolean}} decision
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.decide)
  async decide(decision) {
    await this.context.request("decide", { ...this.#item, body: decision });
  }

  /**
   * @param {number[]} references
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.reference_extraction.api.actions.remove)
  async remove(references) {
    await this.context.request("remove_references", { ...this.#item, body: { references } });
  }

  /**
   * Extracts the references as the user has chosen in the menu, and tells about the result
   *
   * @param {{service: string, attachment: string|null}} wanted without an attachment, the user chooses a file
   * @returns {Promise<void>}
   */
  async start({ service, attachment }) {
    const file = attachment ? null : await Plugin.#chooseFile();
    if (!attachment && !file) {
      return;
    }
    const item = this.#item;
    const result = await this.#extractWithText(service, attachment ? { attachment } : { file });
    if (!result) {
      return;
    }
    const texts = [
      this.tr("References that were found: %1, new in this list: %2.", result.found, result.new),
      result.left_out && this.tr("Not kept, because they are not in the library: %1.", result.left_out),
      ...result.problems
    ];
    const text = texts.filter(Boolean).join(" ");
    if (item === this.#item && result.new) {
      this.actionBar.showMessage(text);
    } else {
      await this.context.dialogs.alert(text, this.tr("Extract references").toString());
    }
    if (result.search) {
      await this.findRecords({ job: result.search }, item);
    }
  }

  /**
   * Looks up references as the user has asked, and tells about the result
   *
   * @param {{reference?: number, job?: string}} [wanted] only one reference, or a search that the server has started
   * @param {{library: string, key: string}} [item] to which the search belongs
   * @returns {Promise<void>}
   */
  async findRecords(wanted = {}, item = this.#item) {
    const { findRecords } = bibliograph.plugins.reference_extraction.api.actions;
    const { found, suggested, missing, problems } = await this.context.call(findRecords, wanted);
    // For another item, the list tells enough when the user is back
    if (item === this.#item) {
      const text = this.tr("Records found: %1, suggestions to decide about: %2, not found: %3.", found, suggested, missing);
      this.actionBar.showMessage([text, ...problems].join(" "));
    }
  }

  /**
   * Extracts the references. If the PDF has no text, another plugin can recognize it first.
   *
   * @param {string} service
   * @param {{attachment: string}|{file: File}} source
   * @returns {Promise<{found: number, new: number, left_out: number, problems: string[], search: string}|null>} null if there was no text, and the
   *   user does not go on
   */
  async #extractWithText(service, source) {
    const { extract } = bibliograph.plugins.reference_extraction.api.actions;
    const item = this.#item;
    try {
      return await this.context.call(extract, { service, ...source });
    } catch (error) {
      const key = error.code === "no_text_layer" && error.details.attachment;
      if (!key) {
        throw error;
      }
      const { recognizeText } = bibliograph.plugins.references.api.actions;
      const attachment = await this.context.call(recognizeText, { key, reason: error.message });
      if (attachment === undefined) {
        throw error; // No plugin can do it
      }
      const question = this.tr("The text of the PDF was recognized. Extract the references now?");
      if (!attachment || !(await this.context.dialogs.confirm(question, this.tr("Extract references").toString()))) {
        return null;
      }
      if (item !== this.#item) {
        throw new Error(this.tr("Please select the item again, and extract the references there."));
      }
      return this.context.call(extract, { service, attachment });
    }
  }

  /**
   * Adds the ticked references, and tells about it
   *
   * @returns {Promise<void>}
   */
  async addTicked() {
    const { state, actions } = bibliograph.plugins.citation_links.api;
    const ids = this.context.get(state.ticked);
    const { add } = bibliograph.plugins.reference_extraction.api.actions;
    const { items, relations, problems } = await this.context.call(add, ids);
    await this.context.call(actions.tick, []);
    await this.context.call(actions.reload);
    const text = this.tr("New items: %1. New relations: %2.", items.length, relations);
    this.actionBar.showMessage([text, ...problems].join(" "));
  }

  // Helpers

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
      if (this.#cancelled) {
        this.#cancelled = "";
      } else if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }

  /** @returns {Promise<File|null>} null if the user has chosen none */
  static #chooseFile() {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".pdf,application/pdf";
    return new Promise(resolve => {
      input.addEventListener("change", () => resolve(input.files[0] ?? null));
      input.addEventListener("cancel", () => resolve(null));
      input.click();
    });
  }
}
