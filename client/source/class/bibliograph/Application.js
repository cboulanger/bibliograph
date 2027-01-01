/**
 * The Bibliograph client: the window with its extension points, and the parts of the core.
 *
 * The object ID of the application is `application`, which is fixed by qx.core.Id. Which IDs plugins may use is documented
 * in {@link bibliograph.api}.
 *
 * @asset(bibliograph/*)
 */
@qx.define.Class()
class Application extends qx.application.Standalone {
  /** The only URL besides the API description in {@link bibliograph.io.Server}; EventSource needs one */
  static EVENTS_URL = "/api/v1/events";

  /** Where the browser keeps the choice between light and dark, so that it applies before login too */
  static COLOR_SCHEME = "bibliograph.colorScheme";

  /** @type {bibliograph.runtime.Store} */
  #store;

  /** @type {bibliograph.runtime.Manager} */
  #manager;

  /** @type {bibliograph.io.Server} */
  #server;

  /** @type {bibliograph.io.Jobs} */
  #jobs;

  /** @type {bibliograph.io.EventStream|null} */
  #events = null;

  /** @type {bibliograph.ui.Dialogs} */
  #dialogs;

  /** @type {bibliograph.ui.DropHighlight} */
  #dropHighlight;

  /** @type {Map<bibliograph.runtime.Declaration, bibliograph.StateValue>} */
  #stateValues = new Map();

  /** Stands for all visitors without an account, where users have their ID */
  static VISITOR = "visitor";

  /** @type {string|null} ID of the user whose plugins run */
  #userId = null;

  /** @type {string|null} the same at the latest update of the plugins */
  #updatedFor = null;

  /** Whether the server has not yet told who the user is. Until then, neither the window nor the login page is right */
  #isStarting = true;

  /** @type {string|null} the user and the active plugins of the latest update, to notice changes */
  #active = null;

  /** @override */
  main() {
    super.main();
    if (qx.core.Environment.get("qx.debug")) {
      qx.log.appender.Native;
    }
    // Before the first widget, so that nothing is drawn twice
    this.setColorScheme(window.localStorage.getItem(Application.COLOR_SCHEME));
    this.#dialogs = new bibliograph.ui.Dialogs(this);
    this.#server = new bibliograph.io.Server({
      onSecretRequired: details => this.#askForSecret(details),
      onSessionEnded: () => this.#checkSession()
    });
    this.#jobs = new bibliograph.io.Jobs(id => this.#server.call("core.get_job", { job_id: id }));
    this.#store = new bibliograph.runtime.Store({
      report: (label, error) => this.report(label, error),
      check: bibliograph.StateValue.matches,
      mirror: changes => changes.forEach((value, key) => this.#stateValues.get(key)?.setValue(value))
    });
    this.#manager = new bibliograph.runtime.Manager({
      store: this.#store,
      phases: Object.values(bibliograph.api.phases),
      report: (label, error) => this.report(label, error),
      createContext: (definition, scope) => new bibliograph.Context(this, this.#manager, definition, scope)
    });

    this.getRoot().add(this.getQxObject("login"), { left: "30%", top: "20%" });
    this.getRoot().add(this.getQxObject("window"), { edge: 0 });
    this.#dropHighlight = new bibliograph.ui.DropHighlight(this.getRoot());
    this.#start();
  }

  /** @returns {bibliograph.runtime.Store} */
  getStore() {
    return this.#store;
  }

  /** @returns {bibliograph.runtime.Manager} */
  getManager() {
    return this.#manager;
  }

  /** @returns {bibliograph.io.Server} */
  getServer() {
    return this.#server;
  }

  /** @returns {bibliograph.io.Jobs} */
  getJobs() {
    return this.#jobs;
  }

  /** @returns {bibliograph.ui.Dialogs} */
  getDialogs() {
    return this.#dialogs;
  }

  /**
   * An object whose property `value` follows a state key
   *
   * @param {bibliograph.runtime.Declaration} key
   * @returns {bibliograph.StateValue}
   */
  getStateValue(key) {
    if (!this.#stateValues.has(key)) {
      const value = new bibliograph.StateValue();
      value.setValue(this.#store.get(key));
      this.#stateValues.set(key, value);
    }
    return this.#stateValues.get(key);
  }

  /**
   * Writes an error to the log. In a public library of others, many plugins ask for something that only members can see, which
   * is no error.
   *
   * @param {string} label plugin and method
   * @param {Error} error
   */
  report(label, error) {
    if (error?.code === "forbidden" && this.#store.get(bibliograph.api.state.right) === "visit") {
      return;
    }
    this.error(`${label}: ${error?.message ?? error}`, error);
  }

  /**
   * Chooses the light or the dark version of the theme, also for the next start in this browser
   *
   * @param {string|null} choice "light" or "dark"; anything else follows the system
   */
  setColorScheme(choice) {
    const known = ["light", "dark"].includes(choice);
    qxl.bootlace.ColorScheme.getInstance().setChoice(known ? choice : "system");
    if (known) {
      window.localStorage.setItem(Application.COLOR_SCHEME, choice);
    } else {
      window.localStorage.removeItem(Application.COLOR_SCHEME);
    }
  }

  /**
   * Shows the window and starts the plugins, or shows the login form and stops them.
   *
   * @param {{id: string}|null} user
   * @param {boolean} isVisitor whether somebody without an account can come in
   */
  showUser(user, isVisitor) {
    const id = user?.id ?? (isVisitor ? Application.VISITOR : null);
    this.getQxObject("login").setVisibility(id || this.#isStarting ? "excluded" : "visible");
    this.getQxObject("window").setVisibility(id ? "visible" : "excluded");
    if (this.#userId === id) {
      return;
    }
    this.#userId = id;
    this.#events?.close();
    this.#events = user ? this.#connect() : null;
    this.updatePlugins().catch(error => this.report("core", error));
  }

  /**
   * Shows what belongs to the public libraries: the way to the login page and back, and the links that the law requires
   *
   * @param {{offers_login: boolean, imprint: string, privacy: string, libraries: object[]}|null} info
   * @param {boolean} isVisitor
   */
  showPublicAccess(info, isVisitor) {
    this.getQxObject("toolbar").showVisitor(isVisitor, Boolean(info?.offers_login));
    this.getQxObject("login").offerWayBack(Boolean(info?.libraries.length));
    const footer = this.getQxObject("footer");
    const hasLinks = ["imprint", "privacy"].map(id => {
      const address = info?.[id] ?? "";
      const link = `<a href="${qx.bom.String.escape(address)}" target="_blank" rel="noopener noreferrer" style="color: inherit">${qx.bom.String.escape(footer.getQxObject(id).getUserData("label").toString())}</a>`;
      footer.getQxObject(id).set({ value: address ? link : "", visibility: address ? "visible" : "excluded" });
      return Boolean(address);
    });
    footer.setVisibility(isVisitor && hasLinks.includes(true) ? "visible" : "excluded");
  }

  /**
   * Makes those plugins and extensions run that are active on the server; none if nobody is logged in.
   *
   * @returns {Promise<void>}
   */
  async updatePlugins() {
    const user = this.#userId;
    const active = user ? await this.#server.call("core.active_plugins") : [];
    const signature = JSON.stringify([user, active]);
    if (user !== this.#userId || signature === this.#active) {
      return;
    }
    this.#active = signature;
    this.#server.refresh();
    if (this.#updatedFor !== user) {
      // Plugins know only the user for whom they have started
      this.#updatedFor = user;
      await this.#manager.update([this.#coreDefinition()]);
    }
    await this.#manager.update([this.#coreDefinition(), ...(await this.#definitions(active))]);
  }

  /** @returns {bibliograph.ui.Login} */
  @qx.define.Object()
  login() {
    const login = new bibliograph.ui.Login();
    login.exclude();
    login.addListener("login", async event => {
      try {
        await this.#manager.call(bibliograph.api.actions.login, event.getData());
        login.showMessage("");
      } catch (error) {
        login.showMessage(error.message);
      }
    });
    login.addListener("forgetArrival", () => this.#manager.call(bibliograph.api.actions.forgetArrival));
    login.addListener("leave", () => this.#manager.call(bibliograph.api.actions.leaveLogin));
    return login;
  }

  /** @returns {qx.ui.container.Composite} everything that is visible after login */
  @qx.define.Object()
  window() {
    const window = new qx.ui.container.Composite(new qx.ui.layout.VBox());
    window.exclude();
    window.add(this.getQxObject("toolbar"));
    window.add(this.getQxObject("panes"), { flex: 1 });
    window.add(this.getQxObject("statusbar"));
    window.add(this.getQxObject("footer"));
    return window;
  }

  /** @returns {qx.ui.container.Composite} links for visitors, with `imprint` and `privacy` */
  @qx.define.Object()
  footer() {
    const footer = new qx.ui.container.Composite(new qx.ui.layout.HBox(15, "right")).set({ padding: 5, visibility: "excluded" });
    const labels = { imprint: this.tr("Imprint"), privacy: this.tr("Privacy") };
    for (const [id, text] of Object.entries(labels)) {
      const label = new qx.ui.basic.Label().set({ rich: true, textColor: "text-muted" });
      label.setUserData("label", text);
      footer.add(label);
      footer.addOwnedQxObject(label, id);
    }
    return footer;
  }

  /** @returns {qx.ui.splitpane.Pane} sidebar and workspace */
  @qx.define.Object()
  panes() {
    const panes = new qx.ui.splitpane.Pane("horizontal").set({ decorator: null });
    panes.add(this.getQxObject("sidebar"), 1);
    panes.add(this.getQxObject("workspace"), 3);
    return panes;
  }

  /** @returns {bibliograph.ui.Toolbar} */
  @qx.define.Object()
  toolbar() {
    const toolbar = new bibliograph.ui.Toolbar();
    toolbar.getQxObject("login").addListener("execute", () => this.#manager.call(bibliograph.api.actions.openLogin));
    return toolbar;
  }

  /** @returns {qx.ui.container.Composite} panels of plugins at the left edge */
  @qx.define.Object()
  sidebar() {
    return new qx.ui.container.Composite(new qx.ui.layout.VBox()).set({ minWidth: 150, width: 280 });
  }

  /** @returns {qx.ui.tabview.TabView} pages of plugins */
  @qx.define.Object()
  workspace() {
    return new qx.ui.tabview.TabView().set({ contentPadding: 0, minWidth: 300 });
  }

  /** @returns {qx.ui.container.Composite} short information of plugins */
  @qx.define.Object()
  statusbar() {
    return new qx.ui.container.Composite(new qx.ui.layout.HBox(15)).set({ padding: 5 });
  }

  /**
   * Starts the core and continues the session
   *
   * @returns {Promise<void>}
   */
  async #start() {
    const { actions, points } = bibliograph.api;
    await this.#manager.update([this.#coreDefinition()]);
    const toolbar = this.getQxObject("toolbar");
    const [sidebar, statusbar] = ["sidebar", "statusbar"].map(id => this.getQxObject(id));
    const buttons = new bibliograph.ui.MenuSlot(toolbar, toolbar.getButtons(), {
      sections: [{ id: "add" }, { id: "output" }, { id: "more" }],
      createSeparator: () => new qx.ui.toolbar.Separator()
    });
    this.#manager.watch(points.toolbar, contributions => buttons.show(contributions));
    this.#fill(points.toolbarEnd, this.getQxObject("toolbar/end"));
    this.#fill(points.sidebar, sidebar, { frame: sidebar });
    this.#fill(points.statusbar, statusbar, { frame: statusbar });
    const workspace = this.getQxObject("workspace");
    this.#fill(points.workspace, workspace);
    this.#manager.watch(points.workspace, ({ length }) => {
      workspace.getChildControl("bar").setVisibility(length > 1 ? "visible" : "excluded");
    });
    this.#fillMenus();
    window.addEventListener("hashchange", () => this.#followLoginLink());
    await this.#followLoginLink();
    try {
      await this.#manager.call(actions.login);
    } catch (error) {
      this.report("core", error);
      this.getQxObject("login").showMessage(error.message);
    }
    this.#isStarting = false;
    this.showUser(this.#store.get(bibliograph.api.state.user), this.#store.get(bibliograph.api.state.visitor));
  }

  /**
   * Members find the login page with `#login` in the address, also if visitors have no button for it
   *
   * @returns {Promise<void>}
   */
  async #followLoginLink() {
    if (bibliograph.api.takeFromAddress("login") !== null) {
      await this.#manager.call(bibliograph.api.actions.openLogin);
    }
  }

  /**
   * Shows the contributions to a part of the window
   *
   * @param {bibliograph.runtime.Declaration} point
   * @param {qx.ui.core.Widget} owner
   * @param {{container?: qx.ui.core.Widget, frame?: qx.ui.core.Widget}} [options] see {@link bibliograph.ui.Slot}
   */
  #fill(point, owner, options) {
    const slot = new bibliograph.ui.Slot(owner, options);
    this.#manager.watch(point, contributions => slot.show(contributions));
  }

  /** @returns {boolean} whether the user is an administrator */
  isAdmin() {
    return Boolean(this.#store.get(bibliograph.api.state.user)?.is_admin);
  }

  /** Shows the name of the user, and the contributions to the menus of the toolbar. Their sections are documented in the API */
  #fillMenus() {
    const { points, state } = bibliograph.api;
    const [user, admin, library] = ["user", "admin", "library"].map(id => this.getQxObject(`toolbar/${id}`));
    const fill = (point, button, options) => {
      const slot = new bibliograph.ui.MenuSlot(button, button.getMenu(), options);
      this.#manager.watch(point, contributions => slot.show(contributions));
      return slot;
    };

    fill(points.userMenu, user, { sections: [{ id: "user" }, { id: "account" }, { id: "session" }] });

    let [hasEntries, isAdmin] = [false, false];
    const showAdmin = () => admin.setVisibility(hasEntries && isAdmin ? "visible" : "excluded");
    fill(points.adminMenu, admin, {
      sections: [
        { id: "access", label: this.tr("Users and access") },
        { id: "system", label: this.tr("System") },
        { id: "data", label: this.tr("Data") }
      ],
      onChange: ({ length }) => {
        hasEntries = length > 0;
        showAdmin();
      }
    });
    const showUser = () => {
      const current = this.#store.get(state.user);
      user.setLabel(current?.name ?? "");
      isAdmin = this.isAdmin();
      showAdmin();
    };
    this.getStateValue(state.user).addListener("changeValue", showUser);
    showUser();

    // The heading is the name of the open library
    const slot = fill(points.libraryMenu, library, {
      sections: [{ id: undefined, label: " " }],
      showsSources: () => this.isAdmin(),
      onChange: ({ length }) => library.setVisibility(length ? "visible" : "excluded")
    });
    const showLibrary = () => {
      const open = this.#store.get(state.libraries).find(({ id }) => id === this.#store.get(state.library));
      slot.setHeading(undefined, open?.name ?? "");
      library.setEnabled(Boolean(open));
    };
    [state.libraries, state.library].forEach(key => this.getStateValue(key).addListener("changeValue", showLibrary));
    showLibrary();
  }

  /**
   * Receives events of the server until the user changes
   *
   * @returns {bibliograph.io.EventStream}
   */
  #connect() {
    const user = this.#userId;
    const onEvent = (type, data) => {
      const event = bibliograph.declare.serverEvent(type);
      if (event) {
        this.#manager.emit(event, data);
      }
    };
    const onRefused = async () => {
      await this.#checkSession();
      if (this.#userId === user) {
        this.#events = this.#connect();
      }
    };
    return new bibliograph.io.EventStream(Application.EVENTS_URL, onEvent, onRefused);
  }

  /**
   * Shows the login form if the session has ended
   *
   * @returns {Promise<void>}
   */
  async #checkSession() {
    try {
      await this.#manager.call(bibliograph.api.actions.login);
    } catch (error) {
      this.report("core", error);
      return;
    }
    if (!this.#store.get(bibliograph.api.state.user)) {
      // Whatever was running then has failed, and may have said so before the login page appeared
      this.#dialogs.dismissMessages();
    }
  }

  /** @returns {bibliograph.runtime.Manager.Definition} */
  #coreDefinition() {
    return {
      id: "core",
      clazz: bibliograph.CorePlugin,
      create: context => new bibliograph.CorePlugin(context, this)
    };
  }

  /**
   * Finds the classes of the active plugins and loads their extensions
   *
   * @param {Array<{id: string, requires: string[], late: string[], optional: string[],
   *   extensions: Array<{url: string, needs: string[]}>}>} plugins
   * @returns {Promise<bibliograph.runtime.Manager.Definition[]>}
   */
  async #definitions(plugins) {
    const classes = new Map(plugins.map(({ id }) => [id, qx.Class.getByName(`bibliograph.plugins.${id}.Plugin`)]));
    // Plugins that exist only on the server do not matter here
    const compiled = ids => ids.filter(id => classes.get(id));
    const definitions = await Promise.all(
      plugins.map(async ({ id, requires, late, optional, extensions }) => {
        const plugin = { id, clazz: classes.get(id), requires: compiled(requires), late: compiled(late), optional };
        const loaded = await Promise.all(
          extensions.map(async ({ url, needs }) => {
            const name = url.slice(url.lastIndexOf("/") + 1);
            try {
              const { default: clazz } = await import(/* webpackIgnore: true */ url);
              return { id: `${id}/${name}`, clazz, requires: compiled([id, ...requires, ...late, ...needs]) };
            } catch (error) {
              this.report(`${id}/${name}`, error);
              return null;
            }
          })
        );
        return [plugin.clazz && plugin, ...loaded].filter(Boolean);
      })
    );
    return definitions.flat();
  }

  /**
   * Asks for a missing secret and stores it
   *
   * @param {{service: string, labels: Record<string, string>, description: Record<string, string>, help_url: string,
   *   can_store: boolean}} details
   * @returns {Promise<boolean>} whether it was stored
   */
  async #askForSecret({ service, labels, description, help_url: helpUrl, can_store: canStore }) {
    if (!canStore) {
      return false;
    }
    const { localize } = bibliograph.api;
    const request = this.tr("Please enter the password or key for “%1”.", localize(labels));
    const message = [request, localize(description)].filter(Boolean).join(" ");
    const value = await this.#dialogs.prompt(message, { password: true, helpUrl });
    if (!value) {
      return false;
    }
    await this.#server.call("core.store_secret", { service, body: { value } });
    return true;
  }
}
