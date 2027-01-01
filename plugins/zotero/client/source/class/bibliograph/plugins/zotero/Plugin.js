/**
 * The client side: connects libraries with Zotero, shows how the open one is synchronized, and lets users decide about conflicts.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/view-refresh.png)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.zotero.api.state;

  /** @type {bibliograph.plugins.zotero.SyncWindow|null} */
  #window = null;

  /** @type {bibliograph.plugins.zotero.ConnectWindow|null} */
  #connecting = null;

  /** @type {bibliograph.plugins.zotero.AccountWindow|null} */
  #account = null;

  /** @type {bibliograph.plugins.zotero.RegistrationWindow|null} */
  #registering = null;

  /** @type {Set<bibliograph.plugins.zotero.Visit>} those that have no answer yet */
  #visits = new Set();

  /** Number of conflicts that the window shows */
  #shown = 0;

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.status)
  statusLabel() {
    this.label = new qx.ui.basic.Label().set({ cursor: "pointer" });
    this.label.addListener("tap", () => this.explain());
    return [{ id: "zotero", widget: this.label }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.libraryMenu)
  buttons() {
    const command = this.context.command({
      label: this.tr("Synchronization with Zotero"),
      icon: "icon/16/actions/view-refresh.png",
      execute: () => this.openWindow()
    });
    this.button = new qx.ui.menu.Button(null, null, command).set({ visibility: "excluded" });
    return [{ id: "zotero", widget: this.button, order: 10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.newLibraryMenu)
  newLibraryEntries() {
    const command = this.context.command({ label: "Zotero …", icon: "@BootstrapIcons/link-45deg/16", execute: () => this.connectLibraries() });
    this.connectButton = new qx.ui.menu.Button(null, null, command);
    return [{ id: "zotero", widget: this.connectButton }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.adminMenu)
  adminButtons() {
    const command = this.context.command({
      label: this.tr("Registration at Zotero …"),
      icon: "@BootstrapIcons/box-arrow-in-right/16",
      admin: true,
      execute: () => this.openRegistration()
    });
    this.registrationButton = new qx.ui.menu.Button(null, null, command);
    return [{ id: "zotero", section: "access", widget: this.registrationButton, order: 10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.userMenu)
  userButtons() {
    const command = this.context.command({
      label: this.tr("Zotero account …"),
      icon: "@BootstrapIcons/person/16",
      execute: () => this.openAccount()
    });
    this.accountButton = new qx.ui.menu.Button(null, null, command).set({ visibility: "excluded" });
    return [{ id: "zotero", section: "account", widget: this.accountButton, order: 20 }];
  }

  /**
   * Shows the entry in the menu of the user only if there is something to do
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  async showAccountButton() {
    if (this.context.isVisitor) {
      return;
    }
    const { sign_in: signIn, connected, may_create: mayCreate, has_key: hasKey } = await this.context.request("own_account");
    if (signIn === "possible" || connected || mayCreate || hasKey) {
      this.accountButton.show();
    }
  }

  // State

  /**
   * @param {{library: string|null}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<Record<string, unknown>|null>|null}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.zotero.api.state.loaded, [bibliograph.api.state.library])
  loadStatus({ library }, { signal }) {
    return library ? this.#load(library, signal) : null;
  }

  /**
   * @param {{loaded: Record<string, unknown>|null}} state
   * @returns {Record<string, unknown>|null} what was loaded, until the server reports something new
   */
  @bibliograph.annotation.computed(
    bibliograph.plugins.zotero.api.state.status,
    [bibliograph.api.state.library, bibliograph.plugins.zotero.api.state.loaded],
    { editable: true }
  )
  firstStatus({ loaded }) {
    return loaded;
  }

  /**
   * @param {{status: Record<string, unknown>|null, right: string|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.zotero.api.state.status, bibliograph.api.state.right)
  showStatus({ status }) {
    const isCopy = status?.mode === "copy";
    this.button.setVisibility(isCopy ? "visible" : "excluded");
    const attention = isCopy && !status.phase && Boolean(status.error || status.conflicts || status.problems.length);
    const direct = status?.limit ? this.tr("Zotero: read-only") : "";
    this.label.set({ value: isCopy ? this.#summary(status) : direct, textColor: attention ? "invalid" : null });
    if (!isCopy) {
      this.#window?.cancel();
    } else if (this.#window) {
      this.#update(status);
    }
  }

  // Actions

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.zotero.api.actions.synchronize)
  async synchronize() {
    await this.context.request("synchronize", { library: this.context.get(bibliograph.api.state.library) });
  }

  /**
   * @param {{library: string, status: Record<string, unknown>}} event
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.zotero.api.actions.report)
  report({ library, status }, { set }) {
    if (library === this.context.get(bibliograph.api.state.library)) {
      set({ status });
    }
  }

  // Events

  /**
   * @param {{library: string, status: {mode: string, can_edit: boolean}}} event
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.zotero.api.events.status)
  async noticeStatus({ library, status }) {
    await this.context.call(bibliograph.plugins.zotero.api.actions.report, { library, status });
    const { state, actions } = bibliograph.plugins.references.api;
    const info = this.context.get(state.info);
    // The key can be another one, or allow something else than before. Without `info`, the library could not be opened yet
    const isOutdated = info ? status.mode !== "copy" || info.can_edit !== status.can_edit : !status.phase;
    if (library === this.context.get(bibliograph.api.state.library) && isOutdated) {
      await this.context.call(actions.reload, { info: true });
    }
  }

  /**
   * The user comes back from Zotero, perhaps in another window of Bibliograph
   *
   * @param {{id: string}} event
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.zotero.api.events.answered)
  async noticeAnswer({ id }) {
    await Promise.all([...this.#visits].filter(visit => visit.getRequestId() === id).map(visit => visit.check()));
  }

  /**
   * Events may have been missed while there was no connection
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async readAgain() {
    await Promise.all([...this.#visits].map(visit => visit.check()));
    const library = this.context.get(bibliograph.api.state.library);
    if (library) {
      const status = await this.#load(library, this.context.signal);
      await this.context.call(bibliograph.plugins.zotero.api.actions.report, { library, status });
    }
  }

  // Windows

  /**
   * Lets the user connect libraries, and opens the first one
   *
   * @param {boolean} [isForKey] whether the user wants to get a key first
   * @returns {Promise<void>}
   */
  async connectLibraries(isForKey = false) {
    if (this.#connecting) {
      return;
    }
    const view = new bibliograph.plugins.zotero.ConnectWindow({
      loadAccount: () => this.context.request("account"),
      changeKey: value => this.context.request("change_key", { body: { value } }),
      visitZotero: rights => this.#visitZotero(() => this.context.request("request_key", { body: rights })),
      useKey: (visit, answer) => this.#useKey(visit, answer),
      connect: async library => (await this.context.request("connect_library", { body: library })).id
    });
    this.#connecting = view;
    this.connectButton.addOwnedQxObject(view, "window");
    const stop = () => view.cancel();
    this.context.signal.addEventListener("abort", stop);
    const closed = view.edit();
    view.load().then(() => isForKey && !view.isDisposed() && view.askForKey());
    const created = await closed;
    this.context.signal.removeEventListener("abort", stop);
    this.#connecting = null;
    if (created && !this.context.signal.aborted) {
      await this.context.call(bibliograph.api.actions.openNewLibrary, created[0]);
    }
  }

  /**
   * Shows what the user has to do with Zotero, until the user closes the window
   *
   * @returns {Promise<void>}
   */
  async openAccount() {
    const load = () => this.context.request("own_account");
    if (this.#account) {
      return;
    }
    const account = await load();
    if (this.#account || this.context.signal.aborted) {
      return;
    }
    const view = new bibliograph.plugins.zotero.AccountWindow({
      account,
      load,
      connect: () => this.#visitZotero(() => this.context.request("connect_account")),
      disconnect: async ({ has_password: hasPassword }) => {
        if (!hasPassword) {
          const request = this.tr("You have no password yet, and need one to log in after disconnecting the account. Enter a new password with at least 8 characters.");
          const password = await this.context.dialogs.prompt(request, { password: true });
          if (password) {
            await this.context.request("disconnect_account", { body: { password } });
          }
          return;
        }
        const question = this.tr("Disconnect the account? Then you need your password to log in to Bibliograph. Your key and your libraries stay.");
        if (await this.context.dialogs.confirm(question)) {
          await this.context.request("disconnect_account", { body: {} });
        }
      },
      removeKey: async () => {
        const question = this.tr("Remove the key? Libraries that use it cannot be synchronized any more. The key itself stays valid, until you delete it at Zotero.");
        if (await this.context.dialogs.confirm(question)) {
          await this.context.request("core.delete_secret", { service: "zotero.key" });
        }
      }
    });
    this.#account = view;
    this.accountButton.addOwnedQxObject(view, "window");
    const stop = () => view.cancel();
    this.context.signal.addEventListener("abort", stop);
    const result = await view.edit();
    this.context.signal.removeEventListener("abort", stop);
    this.#account = null;
    if (result === "key") {
      await this.connectLibraries(true);
    }
  }

  /**
   * Shows the window for the registration of this server at Zotero, until the administrator closes it
   *
   * @returns {Promise<void>}
   */
  async openRegistration() {
    if (this.#registering) {
      return;
    }
    const registration = await this.context.request("registration");
    if (this.#registering || this.context.signal.aborted) {
      return;
    }
    const view = new bibliograph.plugins.zotero.RegistrationWindow({
      registration,
      save: body => this.context.request("register", { body }),
      tryOut: () => this.#visitZotero(() => this.context.request("try_registration")),
      remove: async () => {
        const question = this.tr("Remove the registration? Then users have to copy their keys from Zotero themselves. Keys that are stored already still work.");
        if (!(await this.context.dialogs.confirm(question))) {
          return null;
        }
        await this.context.request("unregister");
        return this.context.request("registration");
      }
    });
    this.#registering = view;
    this.registrationButton.addOwnedQxObject(view, "window");
    const stop = () => view.cancel();
    this.context.signal.addEventListener("abort", stop);
    await view.edit();
    this.context.signal.removeEventListener("abort", stop);
    this.#registering = null;
  }

  /**
   * Opens Zotero in another window
   *
   * @param {() => Promise<bibliograph.plugins.zotero.Visit.Started>} begin
   * @returns {bibliograph.plugins.zotero.Visit}
   */
  #visitZotero(begin) {
    const visit = new bibliograph.plugins.zotero.Visit({
      begin,
      load: id => this.context.request("request_progress", { request_id: id }),
      cancel: id => this.context.request("cancel_request", { request_id: id })
    });
    this.#visits.add(visit);
    visit.getAnswer().then(() => this.#visits.delete(visit));
    return visit;
  }

  /**
   * Asks before libraries stop working with a new key
   *
   * @param {bibliograph.plugins.zotero.Visit} visit
   * @param {bibliograph.plugins.zotero.Visit.Progress} answer
   * @returns {Promise<boolean>} whether the key is stored
   */
  async #useKey(visit, { state, username, libraries }) {
    if (state !== "question") {
      return true;
    }
    const names = libraries.map(name => `• ${name}`).join("\n");
    const question = this.tr("The new key belongs to the account “%1” at Zotero, and gives no access to these libraries. With it, they cannot be synchronized any more. Use it anyway?", username);
    const request = { request_id: visit.getRequestId() };
    if (!(await this.context.dialogs.confirm(`${question}\n\n${names}`))) {
      await this.context.request("cancel_request", request);
      return false;
    }
    await this.context.request("accept_request", request);
    return true;
  }

  /**
   * Tells more than the label
   *
   * @returns {Promise<void>}
   */
  async explain() {
    const status = this.context.get(bibliograph.plugins.zotero.api.state.status);
    if (status?.mode === "copy") {
      await this.openWindow();
    } else if (status?.limit) {
      await this.context.dialogs.alert(this.#limit(status.limit));
    }
  }

  /**
   * Shows the window until the user closes it
   *
   * @returns {Promise<void>}
   */
  async openWindow() {
    const { state, actions } = bibliograph.plugins.zotero.api;
    if (this.#window || this.context.get(state.status)?.mode !== "copy") {
      return;
    }
    const library = this.context.get(bibliograph.api.state.library);
    const view = new bibliograph.plugins.zotero.SyncWindow({
      synchronize: () => this.#attempt(() => this.context.call(actions.synchronize)),
      decide: (key, keep) =>
        this.#attempt(async () => {
          await this.context.request("decide", { library, key, body: { keep } });
          await this.#loadConflicts();
        }),
      getLabel: name => this.#label(name)
    });
    this.#window = view;
    this.#shown = 0;
    this.button.addOwnedQxObject(view, "window");
    const stop = () => view.cancel();
    this.context.signal.addEventListener("abort", stop);
    const closed = view.edit();
    this.#update(this.context.get(state.status));
    await closed;
    this.context.signal.removeEventListener("abort", stop);
    this.#window = null;
  }

  /**
   * @param {{conflicts: number, problems: string[], error: string, phase: string|null}} status
   */
  #update(status) {
    this.#window.showStatus(this.#details(status), [status.error, ...status.problems].filter(Boolean), Boolean(status.phase));
    const mayDecide = ["edit", "manage"].includes(this.context.get(bibliograph.api.state.right));
    if (mayDecide && status.conflicts !== this.#shown) {
      this.#attempt(() => this.#loadConflicts());
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async #loadConflicts() {
    const view = this.#window;
    if (view) {
      const conflicts = await this.context.request("conflicts", { library: this.context.get(bibliograph.api.state.library) });
      if (view === this.#window) {
        this.#shown = conflicts.length;
        view.showConflicts(conflicts);
      }
    }
  }

  // Helpers

  /**
   * @param {string} library
   * @param {AbortSignal} signal
   * @returns {Promise<Record<string, unknown>|null>}
   */
  async #load(library, signal) {
    try {
      return await this.context.request("status", { library }, { signal });
    } catch (error) {
      if (error.code === "library_unavailable") {
        return null; // `references` shows the reason
      }
      throw error;
    }
  }

  /**
   * @param {{phase: string|null, done: number, total: number, error: string, conflicts: number, problems: string[],
   *   pending: number, pending_files: number, synchronized: number|null, limit: string|null}} status
   * @returns {string} for the line below the table
   */
  #summary(status) {
    const { phase, error, conflicts, problems, pending, pending_files: files, synchronized } = status;
    if (phase) {
      return this.#progress(status);
    }
    if (conflicts) {
      return this.tr("Zotero: %1 conflicts", conflicts);
    }
    if (error || problems.length) {
      return this.tr("Zotero: there is a problem");
    }
    if (pending || files) {
      return this.tr("Zotero: %1 changes are waiting", pending + files);
    }
    if (!synchronized) {
      return "";
    }
    return status.limit ? this.tr("Zotero: up to date, read-only") : this.tr("Zotero: up to date");
  }

  /**
   * @param {"no_key"|"other_user"|"key"|"role"|null} limit
   * @returns {string} why the library cannot be changed
   */
  #limit(limit) {
    const texts = {
      no_key: this.tr("The library is read-only, because no key for Zotero is stored."),
      other_user: this.tr("The library is read-only, because it belongs to another user of Zotero than the key."),
      role: this.tr("The library is read-only, because the settings of the group in Zotero do not let the owner of the key change it.")
    };
    return texts[limit] ?? this.tr("The library is read-only, because the key for Zotero does not allow changes. Zotero sets the rights to each group separately from those to the user's own library.");
  }

  /**
   * @param {{phase: string, done: number, total: number}} status
   * @returns {string}
   */
  #progress({ phase, done, total }) {
    const texts = {
      download: this.tr("Fetching changes from Zotero"),
      upload: this.tr("Sending changes to Zotero"),
      files: this.tr("Copying files")
    };
    return total ? this.tr("%1: %2 of %3", texts[phase], done, total) : `${texts[phase]} …`;
  }

  /**
   * @param {{phase: string|null, done: number, total: number, can_edit: boolean, pending: number, pending_files: number,
   *   synchronized: number|null}} status
   * @returns {string} for the window
   */
  #details(status) {
    const { phase, can_edit: canEdit, pending, pending_files: files, synchronized } = status;
    const language = qx.locale.Manager.getInstance().getLanguage();
    const time = synchronized && new Date(synchronized * 1000).toLocaleString(language, { dateStyle: "medium", timeStyle: "medium" });
    return [
      phase ? `${this.#progress(status)}.` : "",
      time ? this.tr("Last synchronized: %1.", time) : this.tr("The library was not synchronized completely yet."),
      pending || files ? this.tr("Waiting for Zotero: %1 changes and %2 files.", pending, files) : "",
      synchronized && !canEdit ? this.#limit(status.limit) : ""
    ]
      .filter(text => String(text))
      .join(" ");
  }

  /**
   * @param {string} name a field, or another property of items in Zotero
   * @returns {string}
   */
  #label(name) {
    const info = this.context.get(bibliograph.plugins.references.api.state.info);
    const others = {
      itemType: this.tr("Type"),
      creators: this.tr("Persons"),
      tags: this.tr("Tags"),
      collections: this.tr("Folders"),
      note: this.tr("Note"),
      deleted: this.tr("In the trash")
    };
    return String(others[name] ?? (info ? bibliograph.plugins.references.Schema.label(info.schema, "fields", name) : name));
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @param {() => Promise<void>} run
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
