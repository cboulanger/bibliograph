/**
 * The client side: the window with the settings, the choice of the language, the window with the keys of the user, and the
 * memory for the layout.
 *
 * @asset(qx/icon/${qx.icontheme}/16/categories/system.png)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.preferences.api.state;

  static LANGUAGE = "preferences.language";

  /** @type {string} language of the browser */
  #browserLocale = qx.locale.Manager.getInstance().getLocale();

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.userMenu)
  buttons() {
    const open = this.context.command({
      label: this.tr("Settings"),
      icon: "icon/16/categories/system.png",
      execute: () => this.window.open()
    });
    const button = new qx.ui.menu.Button(null, null, open);
    this.window = new bibliograph.Window(this.tr("Settings")).set({
      layout: new qx.ui.layout.Grow(),
      width: 500,
      height: 400,
      showMinimize: false,
      contentPadding: 10
    });
    this.window.addListener("appear", () => this.window.center());
    this.tabs = new qx.ui.tabview.TabView();
    this.window.add(this.tabs);
    this.window.addOwnedQxObject(this.tabs, "tabs");
    button.addOwnedQxObject(this.window, "window");
    this.context.onStop(() => this.window.destroy());
    return [{ id: "preferences", widget: button, section: "account" }];
  }

  /**
   * @returns {Array<{id: string, label: string, kind: string, init: string, choices: Array<{id: string, label: string}>}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.settings)
  language() {
    const choices = [
      { id: "auto", label: this.tr("As in the browser") },
      { id: "en", label: "English" },
      { id: "de", label: "Deutsch" }
    ];
    return [{ id: Plugin.LANGUAGE, label: this.tr("Language"), kind: "choice", init: "auto", choices }];
  }

  /**
   * The window in which administrators set defaults for all users
   *
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.adminMenu)
  defaultsButton() {
    const window = new bibliograph.Window(this.tr("Defaults for users")).set({
      layout: new qx.ui.layout.VBox(15),
      width: 500,
      height: 300,
      showMinimize: false,
      contentPadding: 10
    });
    window.addListener("appear", () => window.center());
    this.context.onStop(() => window.destroy());
    const text = this.tr("These settings apply to all users who have not chosen something else.");
    window.add(new qx.ui.basic.Label(text).set({ rich: true, wrap: true }));
    this.defaultFields = this.#createFields(bibliograph.plugins.preferences.api.actions.setDefaults);
    window.add(this.defaultFields);
    window.addOwnedQxObject(this.defaultFields, "fields");
    const open = this.context.command({
      label: this.tr("Defaults for users"),
      icon: "@BootstrapIcons/person-gear/16",
      admin: true,
      execute: () => window.open()
    });
    const button = new qx.ui.menu.Button(null, null, open);
    button.addOwnedQxObject(window, "window");
    return [{ id: "preferences-defaults", widget: button, section: "system", order: 1 }];
  }

  /**
   * The user's own keys for other services
   *
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.userMenu)
  keysButton() {
    const { actions, state } = bibliograph.plugins.preferences.api;
    const removeAll = this.context.command({ label: this.tr("Remove all keys"), execute: () => this.removeAllKeys() });
    this.keys = new bibliograph.plugins.preferences.Keys({
      createCommand: options => this.context.command(options),
      removeAll,
      save: async (service, value) => {
        await this.context.request("core.store_secret", { service, body: { value } });
        await this.context.call(actions.reloadSecrets);
      },
      remove: async service => {
        // Something may have been added since the window was opened
        await this.context.call(actions.reloadSecrets);
        const { labels, used_by: users } = this.context.get(state.secrets).find(({ id }) => id === service);
        const question = this.tr("Remove the key for “%1”? These libraries use it, and will not be synchronized any more: %2", bibliograph.api.localize(labels), users.join(", "));
        if (users.length && !(await this.context.dialogs.confirm(question))) {
          return;
        }
        await this.context.request("core.delete_secret", { service });
        await this.context.call(actions.reloadSecrets);
      }
    });
    const open = this.context.command({
      label: this.tr("API keys"),
      execute: async () => {
        // A key can have been stored since, when a function asked for it
        await this.context.call(actions.reloadSecrets);
        this.keys.open();
      }
    });
    const button = new qx.ui.menu.Button(null, null, open);
    button.addOwnedQxObject(this.keys, "window");
    this.context.onStop(() => this.keys.destroy());
    return [{ id: "preferences-keys", widget: button, section: "account", order: 10 }];
  }

  /**
   * @returns {Promise<void>}
   */
  async removeAllKeys() {
    const { dialogs } = this.context;
    await this.context.call(bibliograph.plugins.preferences.api.actions.reloadSecrets);
    const users = this.context.get(bibliograph.plugins.preferences.api.state.secrets).flatMap(service => service.used_by);
    const question = [
      this.tr("Remove all keys that you have stored? Functions that need one will ask for it again."),
      users.length ? this.tr("These libraries use one of them, and will not be synchronized any more: %1", users.join(", ")) : ""
    ]
      .filter(text => String(text))
      .join("\n");
    if (!(await dialogs.confirm(question))) {
      return;
    }
    const { deleted } = await this.context.request("core.delete_secrets");
    await this.context.call(bibliograph.plugins.preferences.api.actions.reloadSecrets);
    // Keys for plugins that do not run are not in the list, so the user could not see that they are gone
    await dialogs.alert(deleted ? this.tr("Keys that were removed: %1", deleted) : this.tr("No keys were stored."));
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.splitpane.Pane}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.layout)
  sidebar() {
    return [{ id: "preferences.sidebar", widget: qx.core.Id.getQxObject("application/panes") }];
  }

  /** Remembers the sizes of panes and the columns of tables */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  rememberLayout() {
    const { points, actions } = bibliograph.plugins.preferences.api;
    this.layout = new bibliograph.plugins.preferences.Layout();
    this.layout.addListener("change", async event => {
      try {
        await this.context.call(actions.set, event.getData());
      } catch (error) {
        // Nobody wants a dialog because of the width of a column
        this.layout.error("The layout could not be stored", error);
      }
    });
    this.context.watch(points.layout, contributions => this.layout.show(contributions));
    this.context.onStop(() => {
      this.layout.stop();
      this.layout.dispose();
    });
  }

  /** Shows the contributions of other plugins, which may come and go */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchContributions() {
    const { points, state, actions } = bibliograph.plugins.preferences.api;
    this.general = new qx.ui.tabview.Page(this.tr("General"));
    this.general.setLayout(new qx.ui.layout.Grow());
    this.fields = this.#createFields(actions.set, this.tabs);
    this.general.add(this.fields);
    this.tabs.add(this.general);
    this.context.watch(points.settings, settings => {
      this.fields.showSettings(settings);
      this.defaultFields.showSettings(settings);
      this.showValues({ own: this.context.get(state.own), defaults: this.context.get(state.defaults) });
    });
    /** @type {Array<{contribution: {widget: qx.ui.core.Widget}, page: qx.ui.tabview.Page}>} */
    let shown = [];
    this.context.watch(points.sections, sections => {
      shown.filter(({ contribution }) => !sections.includes(contribution)).forEach(({ contribution, page }) => {
        this.tabs.removeOwnedQxObject(contribution.widget);
        page.destroy();
      });
      shown = shown.filter(({ contribution }) => sections.includes(contribution));
      for (const contribution of sections.filter(section => !shown.some(entry => entry.contribution === section))) {
        const page = new qx.ui.tabview.Page(contribution.label);
        page.setLayout(new qx.ui.layout.Grow());
        page.add(contribution.widget);
        const showTab = () => page.getChildControl("button").setVisibility(contribution.widget.getVisibility());
        contribution.widget.addListener("changeVisibility", showTab);
        showTab();
        this.tabs.add(page);
        this.tabs.addOwnedQxObject(contribution.widget, contribution.id);
        shown.push({ contribution, page });
      }
    });
  }

  /**
   * A value that is `loaded` would be at its default for a moment, and the language would change twice
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  @bibliograph.annotation.on(bibliograph.plugins.preferences.api.events.changed)
  @bibliograph.annotation.on(bibliograph.plugins.preferences.api.events.defaultsChanged)
  async update() {
    const { state, actions } = bibliograph.plugins.preferences.api;
    await this.context.call(actions.reload);
    this.layout.load(this.context.get(state.own));
  }

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  @bibliograph.annotation.on(bibliograph.api.events.pluginsChanged)
  async updateSecrets() {
    if (this.context.isVisitor) {
      return;
    }
    await this.context.call(bibliograph.plugins.preferences.api.actions.reloadSecrets);
  }

  /**
   * @param {{secrets: bibliograph.plugins.preferences.Keys.Service[]}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.secrets)
  showSecrets({ secrets }) {
    this.keys.showServices(secrets.filter(({ scope }) => scope === "user"));
  }

  /**
   * @param {{own: Record<string, unknown>, defaults: Record<string, unknown>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.own, bibliograph.plugins.preferences.api.state.defaults)
  showValues({ own, defaults }) {
    this.fields?.showValues(own, defaults);
    this.defaultFields.showValues(defaults);
  }

  /**
   * @param {{values: Record<string, unknown>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.values)
  switchLanguage({ values }) {
    const language = values[Plugin.LANGUAGE] ?? "auto";
    const locale = language === "auto" ? this.#browserLocale : language;
    if (qx.locale.Manager.getInstance().getLocale() !== locale) {
      qx.locale.Manager.getInstance().setLocale(locale);
    }
  }

  /**
   * The server stores nothing about visitors, so what they choose lasts until they close the page
   *
   * @param {Record<string, unknown>} values null returns to the default
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.preferences.api.actions.set)
  async set(values, { set }) {
    if (this.context.isVisitor) {
      const { state } = bibliograph.plugins.preferences.api;
      const all = { ...this.context.get(state.own), ...values };
      const own = Object.fromEntries(Object.entries(all).filter(([, value]) => value !== null));
      set({ own, values: { ...this.context.get(state.defaults), ...own } });
      return;
    }
    await this.context.request("set_values", { body: { values } });
    await this.context.call(bibliograph.plugins.preferences.api.actions.reload);
  }

  /**
   * @param {Record<string, unknown>} values
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.preferences.api.actions.setDefaults)
  async setDefaults(values) {
    await this.context.request("set_defaults", { body: { values } });
    await this.context.call(bibliograph.plugins.preferences.api.actions.reload);
  }

  /**
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.preferences.api.actions.reload)
  async reload({ set }) {
    const { own, defaults } = await this.context.request("get_values");
    set({ own, defaults, values: { ...defaults, ...own }, loaded: true });
  }

  /**
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.preferences.api.actions.reloadSecrets)
  async reloadSecrets({ set }) {
    set({ secrets: await this.context.request("core.secrets") });
  }

  /**
   * The value that is stored is never shown
   *
   * @param {bibliograph.plugins.preferences.Keys.Service} service
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.preferences.api.actions.changeSecret)
  async changeSecret({ id, labels, description, help_url: helpUrl, stored }) {
    const { dialogs } = this.context;
    const { localize } = bibliograph.api;
    const label = localize(labels);
    const choice =
      stored &&
      (await dialogs.choose(this.tr("There is a password or key for “%1”.", label), [
        { id: "cancel", label: this.tr("Keep it") },
        { id: "delete", label: this.tr("Delete it") },
        { id: "replace", label: this.tr("Replace it") }
      ]));
    if (choice === "cancel") {
      return;
    }
    if (choice === "delete") {
      await this.context.request("core.delete_secret", { service: id });
    } else {
      const message = [this.tr("Password or key for “%1”:", label), localize(description)].filter(Boolean).join("\n");
      const value = await dialogs.prompt(message, { password: true, helpUrl });
      if (!value) {
        return;
      }
      await this.context.request("core.store_secret", { service: id, body: { value } });
    }
    await this.context.call(bibliograph.plugins.preferences.api.actions.reloadSecrets);
  }

  /**
   * Fields for the contributed settings, which are stored as soon as the user changes one
   *
   * @param {object} action what stores them
   * @param {qx.core.Object} [owner] owner of the fields for their object IDs, if it is not the container
   * @returns {bibliograph.plugins.preferences.Fields}
   */
  #createFields(action, owner) {
    return new bibliograph.plugins.preferences.Fields(async values => {
      try {
        await this.context.call(action, values);
      } catch (error) {
        if (!this.context.signal.aborted) {
          await this.context.dialogs.alert(error.message);
        }
      }
    }, owner);
  }
}
