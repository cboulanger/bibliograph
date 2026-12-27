/**
 * The client side: a tab in the settings of the user with the choice of a model, and a window for administrators.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.inference.api.state;

  /** @type {Map<string, bibliograph.plugins.inference.Services>} pages by the IDs of the lists */
  #pages = new Map();

  // Interface

  /**
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.sections)
  section() {
    this.models = new bibliograph.plugins.inference.Models({
      use: model => this.#attempt(() => this.#choose("choose_model", model)),
      setDefault: model => this.#attempt(() => this.#choose("choose_default", model))
    });
    // The providers are asked only when somebody wants to see the models
    this.models.addListener("appear", () => this.showModels());
    return [{ id: "inference", label: this.tr("Language models"), widget: this.models }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.adminMenu)
  adminButtons() {
    this.window = new bibliograph.Window(this.tr("Language models")).set({
      layout: new qx.ui.layout.Grow(),
      width: 850,
      height: 520,
      showMinimize: false,
      contentPadding: 10
    });
    this.window.addListenerOnce("appear", () => this.window.center());
    this.context.onStop(() => this.window.destroy());
    this.tabs = new qx.ui.tabview.TabView();
    this.usage = new bibliograph.plugins.inference.Usage(() => this.#attempt(() => this.showUsage()));
    this.tabs.add(this.usage);
    this.window.add(this.tabs);
    this.window.addOwnedQxObject(this.usage, "usage");
    const open = this.context.command({
      label: this.tr("Language models"),
      icon: "@BootstrapIcons/chat-square-text/16",
      admin: true,
      execute: async () => {
        await Promise.all([this.showUsage(), this.showServices()]);
        this.window.open();
      }
    });
    const button = new qx.ui.menu.Button(null, null, open);
    button.addOwnedQxObject(this.window, "window");
    return [{ id: "inference", section: "system", widget: button }];
  }

  // State

  /**
   * @param {{library: string|null, revision: number}} state
   * @param {{signal: AbortSignal}} helpers
   * @returns {Promise<boolean>}
   */
  @bibliograph.annotation.loaded(bibliograph.plugins.inference.api.state.allowed, [
    bibliograph.api.state.library,
    bibliograph.plugins.inference.api.state.revision
  ])
  async loadPermission({ library }, { signal }) {
    return Boolean(library) && (await this.context.request("get_permission", { library }, { signal })).allowed;
  }

  /**
   * @param {undefined} _
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.plugins.inference.api.actions.refresh)
  refresh(_, { set }) {
    set({ revision: this.context.get(bibliograph.plugins.inference.api.state.revision) + 1 });
  }

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.inference.api.events.changed)
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async noticeChange() {
    await this.context.call(bibliograph.plugins.inference.api.actions.refresh);
  }

  /**
   * Another key can mean other models
   *
   * @param {{user: {is_admin: boolean}|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.api.state.user,
    bibliograph.plugins.preferences.api.state.secrets,
    bibliograph.plugins.inference.api.state.revision
  )
  update({ user }) {
    this.models.showButtons(Boolean(user?.is_admin));
    if (!user?.is_admin) {
      this.window.close();
    }
    if (user && this.models.isSeeable()) {
      this.showModels();
    }
  }

  // Content

  /**
   * Asks for the models and shows them
   *
   * @returns {Promise<void>}
   */
  async showModels() {
    this.models.showWaiting();
    try {
      const [choice, usage] = await Promise.all([this.context.request("list_models"), this.context.request("get_usage")]);
      if (!this.context.signal.aborted) {
        this.models.showModels(choice);
        this.models.showUsage(usage);
      }
    } catch (error) {
      if (!this.context.signal.aborted) {
        this.models.showError(error.message);
      }
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async showUsage() {
    this.usage.showRows(await this.context.request("get_usage", { days: this.usage.getDays(), everybody: true }));
  }

  /**
   * @returns {Promise<void>}
   */
  async showServices() {
    for (const services of await this.context.request("list_services")) {
      const { id: connector } = services;
      const page = this.#pages.get(connector);
      if (page) {
        page.showServices(services);
        continue;
      }
      const created = new bibliograph.plugins.inference.Services(services, {
        add: values =>
          this.#attempt(async () => {
            await this.context.request("add_service", { connector, body: { values } });
            await this.showServices();
          }),
        remove: (entry, label) =>
          this.#attempt(async () => {
            if (await this.context.dialogs.confirm(this.tr("Remove “%1” and all keys for it?", label))) {
              await this.context.request("remove_service", { connector, entry });
              await this.showServices();
            }
          })
      });
      this.#pages.set(connector, created);
      this.tabs.add(created);
      this.window.addOwnedQxObject(created, `services-${connector}`);
    }
  }

  /**
   * @param {"choose_model"|"choose_default"} operation
   * @param {string|null} model
   * @returns {Promise<void>}
   */
  async #choose(operation, model) {
    await this.context.request(operation, { body: { model } });
    await this.showModels();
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
