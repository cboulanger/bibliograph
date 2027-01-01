/**
 * The client side: windows in which administrators change users, groups, projects, libraries and plugins, and managers their
 * own projects. Changes of roles and members apply at once, names and other text with the button "Save".
 *
 * @asset(qx/icon/${qx.icontheme}/16/apps/preferences-users.png)
 * @asset(qx/icon/${qx.icontheme}/16/apps/utilities-archiver.png)
 * @asset(qx/icon/${qx.icontheme}/16/places/network-workgroup.png)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.access_admin.api.state;

  /** @type {{library: string, view: bibliograph.plugins.access_admin.ShareWindow}|null} the open window for sharing */
  #sharing = null;

  /** @type {Promise<void>} the last time that everything was loaded */
  #reloading = Promise.resolve();

  /** @type {{entry: string, username?: string, library?: string}} what the user has entered in a project or group, but not added */
  #entered = { entry: "" };

  // Interface

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.adminMenu)
  adminButtons() {
    const { Section } = bibliograph.plugins.access_admin;
    this.projects = new Section(this.tr("Projects"), (details, project) => this.#buildProject(details, project));
    this.users = new Section(this.tr("Users"), (details, user) => this.#buildUser(details, user));
    this.groups = new Section(this.tr("Groups"), (details, group) => this.#buildGroup(details, group));
    this.libraries = new Section(this.tr("Libraries"), (details, library) => this.#buildLibrary(details, library));
    this.categories = [
      { id: "library", label: this.tr("Libraries and items") },
      { id: "exchange", label: this.tr("Import, export and citations") },
      { id: "services", label: this.tr("Services on the web") },
      { id: "interface", label: this.tr("Settings and appearance") },
      { id: "administration", label: this.tr("Users and maintenance") },
      { id: "development", label: this.tr("For developers") },
      { id: "other", label: this.tr("Other plugins") }
    ];
    const pane = new bibliograph.plugins.access_admin.PluginPane();
    pane.addListener("switchPlugin", event => this.#attempt(() => this.switchPlugin(event.getData()), this.plugins));
    pane.addListener("openPlugin", event => this.#attempt(() => this.openPlugin(event.getData())));
    this.plugins = new Section(this.tr("Plugins"), (details, plugin) => this.#showPlugin(details, plugin), {
      groups: this.categories,
      pane
    });
    this.plugins.getQxObject("list").setWidth(260);
    this.libraries.getQxObject("add-menu").setToolTipText(this.tr("The type of a library cannot be changed later."));
    this.plugins.getQxObject("add").exclude();
    this.plugins.getQxObject("search").show();
    this.#onExecute(this.projects.getQxObject("add"), () => this.addProject());
    this.#onExecute(this.users.getQxObject("add"), () => this.addUser());
    this.#onExecute(this.groups.getQxObject("add"), () => this.addGroup());
    this.#onExecute(this.libraries.getQxObject("add"), () => this.addLibrary());

    const { projects, users, groups, libraries, plugins } = this;
    this.accessTabs = new qx.ui.tabview.TabView();
    this.accessWindow = this.#createWindow({ projects, users, groups }, this.accessTabs);
    this.settingsWindow = this.#createSettingsWindow();
    this.accessWindow.addOwnedQxObject(this.settingsWindow, "library-settings");
    this.librariesWindow = this.#createWindow({ libraries });
    this.pluginsWindow = this.#createWindow({ plugins });
    const entry = (id, section, label, icon, window) => {
      const widget = this.#createEntry(label, icon, window);
      widget.addOwnedQxObject(window, "window");
      return { id, section, widget };
    };
    const access = entry("access_admin-access", "access", this.tr("Users and projects"), "icon/16/apps/preferences-users.png", this.accessWindow);
    this.accessButton = access.widget;
    return [
      { id: "access_admin-general", section: "system", widget: this.#createGeneral() },
      access,
      entry("access_admin-plugins", "system", this.tr("Plugins"), "@BootstrapIcons/plug/16", this.pluginsWindow),
      entry("access_admin-libraries", "data", this.tr("Libraries"), "icon/16/apps/utilities-archiver.png", this.librariesWindow)
    ];
  }

  /**
   * The entry for the settings of the core. They are loaded when the window opens
   *
   * @returns {qx.ui.menu.Button}
   */
  #createGeneral() {
    const window = new bibliograph.Window(this.tr("General")).set({
      layout: new qx.ui.layout.Grow(),
      width: 600,
      height: 480,
      showMinimize: false,
      contentPadding: 10
    });
    window.addListenerOnce("appear", () => window.center());
    this.context.onStop(() => window.destroy());
    const details = new bibliograph.plugins.access_admin.Details();
    window.add(new qx.ui.container.Scroll(details));
    window.addOwnedQxObject(details, "details");
    const execute = () =>
      this.#attempt(async () => {
        const settings = (await this.context.request("plugin_settings")).find(({ plugin }) => plugin === "core");
        details.clear();
        this.#addSettings(details, "settings", this.tr("Login and users"), settings, "change_plugin_settings", { plugin: "core" });
        window.open();
      });
    const command = this.context.command({ label: this.tr("General"), icon: "@BootstrapIcons/sliders/16", admin: true, execute });
    const button = new qx.ui.menu.Button(null, null, command);
    button.addOwnedQxObject(window, "window");
    return button;
  }

  /**
   * Managers of projects have no menu "Admin", so they find their projects in their own menu
   *
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.userMenu)
  userButtons() {
    this.ownProjects = this.#createEntry(this.tr("My projects"), "icon/16/places/network-workgroup.png", this.accessWindow);
    this.ownProjects.exclude();
    return [{ id: "access_admin", section: "user", widget: this.ownProjects }];
  }

  /**
   * What managers and owners can do with the open library
   *
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.libraryMenu)
  libraryButtons() {
    const { state } = bibliograph.api;
    const add = (id, label, execute, icon) => {
      const command = this.context.command({
        label,
        icon,
        when: {
          keys: [state.library, state.libraries, state.projects],
          test: () => this.#openLibrary()?.right === "manage" && !this.#isForAdministrators(this.#openLibrary().id)
        },
        execute: () => execute(this.#openLibrary())
      });
      return { id: `access_admin-${id}`, widget: new qx.ui.menu.Button(null, null, command), order: 20 };
    };
    const entries = [
      add("share", this.tr("Share …"), ({ id, name }) => this.shareLibrary(id, name), "@BootstrapIcons/people/16"),
      add("rename", this.tr("Rename …"), library => this.renameLibrary(library)),
      add("settings", this.tr("Settings …"), ({ id, name }) => this.openLibrarySettings(id, name)),
      add("delete", this.tr("Delete …"), library => this.deleteLibrary(library))
    ];
    [, , this.librarySettingsButton, this.deleteLibraryButton] = entries.map(({ widget }) => widget);
    return entries;
  }

  /**
   * A library that exists only here. Other plugins add those of other systems
   *
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.newLibraryMenu)
  newLibraryEntries() {
    const command = this.context.command({
      label: this.tr("Library in Bibliograph …"),
      icon: "@BootstrapIcons/collection/16",
      execute: () => this.addOwnLibrary()
    });
    return [{ id: "access_admin", widget: new qx.ui.menu.Button(null, null, command), order: -10 }];
  }

  /**
   * Hides entries that the user cannot use at all
   *
   * @param {{librarySettings: Array<{library: string, for_managers: boolean}>, library: string|null, user: {username: string}|null}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.access_admin.api.state.librarySettings,
    bibliograph.api.state.library,
    bibliograph.api.state.libraries,
    bibliograph.api.state.user
  )
  showLibraryButtons({ librarySettings, library, user }) {
    const hasSettings = librarySettings.some(each => each.library === library && each.for_managers);
    this.librarySettingsButton.setVisibility(hasSettings ? "visible" : "excluded");
    const isOwner = Boolean(user) && this.#openLibrary()?.owner?.username === user.username;
    this.deleteLibraryButton.setVisibility(isOwner ? "visible" : "excluded");
  }

  /** @returns {{id: string, name: string, right: string, owner: {username: string}|null}|undefined} */
  #openLibrary() {
    const { state } = bibliograph.api;
    return this.context.get(state.libraries).find(({ id }) => id === this.context.get(state.library));
  }

  /**
   * @param {string} library
   * @returns {boolean} whether only administrators can open it, so that nobody can share it
   */
  #isForAdministrators(library) {
    const { state, ADMINISTRATION } = bibliograph.api;
    return this.context.get(state.projects).some(({ id, libraries }) => id === ADMINISTRATION && libraries.includes(library));
  }

  /**
   * The user's own password, as a part of the settings
   *
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.sections)
  passwordSection() {
    const details = new bibliograph.plugins.access_admin.Details();
    const old = details.addField("old", this.tr("Old password"), new qx.ui.form.PasswordField());
    const rows = [...details.getChildren()];
    const first = details.addField("new", this.tr("New password"), new qx.ui.form.PasswordField());
    const second = details.addField("repeated", this.tr("Repeat the new password"), new qx.ui.form.PasswordField());
    const save = new qx.ui.form.Button(this.tr("Change password"));
    let isFirst = false;
    // Users with an account at another site may have no password yet
    const show = async () => {
      const { state } = await this.context.request("own_password");
      isFirst = state === "missing";
      rows.forEach(widget => widget.setVisibility(isFirst ? "excluded" : "visible"));
      save.setLabel(isFirst ? this.tr("Set password") : this.tr("Change password"));
    };
    details.addListener("appear", () => this.#attempt(show));
    this.#onExecute(save, async () => {
      if ((first.getValue() ?? "") !== (second.getValue() ?? "")) {
        throw new Error(this.tr("The new passwords are not the same").toString());
      }
      const body = { old: old.getValue() ?? "", new: first.getValue() ?? "" };
      await this.context.request("change_own_password", { body });
      [old, first, second].forEach(field => field.resetValue());
      if (isFirst) {
        await show();
        await this.context.dialogs.alert(this.tr("The password was set. From now on, you can also log in with it."));
        return;
      }
      await this.context.dialogs.alert(this.tr("The password was changed. Please log in again."));
      await this.context.call(bibliograph.api.actions.login);
    });
    details.addRow([{ id: "save", widget: save }]);
    return [{ id: "password", label: this.tr("Password"), widget: details }];
  }

  // State

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  @bibliograph.annotation.on(bibliograph.api.events.pluginsChanged)
  async update() {
    await this.context.call(bibliograph.plugins.access_admin.api.actions.reload);
  }

  /**
   * The rights of the user can be different now, so the session is read again
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.access_admin.api.events.changed)
  async noticeChange() {
    await this.context.call(bibliograph.api.actions.login);
    if (this.context.get(bibliograph.api.state.user)) {
      await Promise.all([this.update(), this.#showSharing()]);
    }
  }

  /**
   * @param {{overview: {is_admin: boolean, users: Array<Record<string, unknown>>, groups: Array<Record<string, unknown>>,
   *   projects: Array<Record<string, unknown>>, libraries: Array<Record<string, unknown>>}|null,
   *   librarySettings: Array<{library: string, for_managers: boolean}>}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.access_admin.api.state.overview,
    bibliograph.plugins.access_admin.api.state.librarySettings
  )
  show({ overview, librarySettings }) {
    const isAdmin = Boolean(overview?.is_admin);
    const isManager = !isAdmin && Boolean(overview?.projects.length);
    this.ownProjects.setVisibility(isManager ? "visible" : "excluded");
    if (!isAdmin) {
      [this.librariesWindow, this.pluginsWindow].forEach(window => window.close());
    }
    if (!librarySettings.length) {
      this.settingsWindow.close();
    }
    if (!isAdmin && !isManager) {
      this.accessWindow.close();
      return;
    }
    // Managers see only the page with their projects, which needs no tab
    this.accessTabs.getChildControl("bar").setVisibility(isAdmin ? "visible" : "excluded");
    if (!isAdmin) {
      this.accessTabs.setSelection([this.projects]);
    }
    this.projects.getQxObject("add").setVisibility(isAdmin ? "visible" : "excluded");
    const label = entry => ({ ...entry, label: entry.name });
    // What a project offers to add depends on these lists
    const [usernames, libraries] = [overview.users.map(({ username }) => username), overview.libraries.filter(library => !library.admin_only)];
    const withSettings = [...new Set(librarySettings.filter(each => each.for_managers).map(({ library }) => library))];
    this.projects.showEntries(overview.projects.map(project => ({ ...label(project), isAdmin, usernames, all: libraries, withSettings })));
    this.groups.showEntries(overview.groups.map(group => ({ ...label(group), usernames })));
    const isWaiting = user => user.is_waiting;
    const waiting = overview.users.filter(isWaiting);
    const nameOf = user => `${user.name} (${user.username})`;
    this.users.showEntries([
      ...waiting.map(user => ({ ...user, label: this.tr("Waiting: %1", nameOf(user)).toString() })),
      ...overview.users.filter(user => !isWaiting(user)).map(user => ({ ...user, label: `${nameOf(user)}${user.is_active ? "" : " –"}` }))
    ]);
    this.accessButton
      .getCommand()
      .setLabel(waiting.length ? this.tr("Users and projects (%1 waiting)", waiting.length) : this.tr("Users and projects"));
  }

  /**
   * @param {{overview: {is_admin: boolean, libraries: Array<{id: string, name: string, kind: string}>,
   *   kinds: Array<{id: string, label: string}>}|null,
   *   librarySettings: Array<{library: string, plugin: string}>}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.access_admin.api.state.overview,
    bibliograph.plugins.access_admin.api.state.librarySettings
  )
  showLibraries({ overview, librarySettings }) {
    const types = (overview?.kinds ?? []).map(kind => ({ id: kind.id, label: this.#kindLabel(kind) }));
    this.libraries.offerTypes(types, kind => this.#attempt(() => this.addLibrary(kind)));
    this.libraries.showEntries(
      (overview?.libraries ?? []).map(library => ({
        ...library,
        // Users can have libraries with the same name
        label: library.owner ? `${library.name} (${library.owner.name})` : library.name,
        kinds: overview.kinds,
        settings: librarySettings.filter(each => each.library === library.id)
      }))
    );
  }

  /**
   * @param {{plugins: Array<bibliograph.plugins.access_admin.Dependencies.PluginInfo & {category: string, optional: string[]}>, secrets: Array<{id: string, scope: string}>}} state
   */
  @bibliograph.annotation.observe(
    bibliograph.plugins.access_admin.api.state.plugins,
    bibliograph.plugins.preferences.api.state.secrets
  )
  showPlugins({ plugins, secrets }) {
    const { Dependencies } = bibliograph.plugins.access_admin;
    const relative = id => {
      const found = plugins.find(plugin => plugin.id === id);
      return { id, name: found?.name ?? id, isInstalled: Boolean(found) };
    };
    this.plugins.showEntries(
      plugins
        .map(plugin => {
          const isOff = Dependencies.isOff(plugins, plugin);
          return {
            ...plugin,
            isOff,
            label: `${plugin.name}${isOff ? " –" : plugin.status === "running" ? "" : " !"}`,
            group: plugin.category,
            categoryLabel: String(this.categories.find(({ id }) => id === plugin.category)?.label ?? plugin.category),
            problem: this.#describeProblem(plugins, plugin, isOff),
            needs: plugin.needs.map(relative),
            uses: plugin.optional.map(relative),
            neededBy: plugins.filter(({ needs }) => needs.includes(plugin.id)).map(({ id }) => relative(id)),
            secrets: secrets.filter(({ id, scope }) => scope === "installation" && id.startsWith(`${plugin.id}.`))
          };
        })
        .sort((a, b) => a.label.localeCompare(b.label))
    );
  }

  /**
   * Selects a plugin
   *
   * @param {string} id also of one that is not installed, because a README can mention it
   */
  openPlugin(id) {
    if (!this.context.get(bibliograph.plugins.access_admin.api.state.plugins).some(plugin => plugin.id === id)) {
      throw new Error(this.tr("The plugin “%1” is not installed.", id).toString());
    }
    this.plugins.select(id);
  }

  /**
   * Switches the selected plugin on or off. If this concerns other plugins, it asks first: those that need the plugin stop
   * with it, and those that it needs have to be on too.
   *
   * @param {boolean} enabled
   * @returns {Promise<void>}
   */
  async switchPlugin(enabled) {
    const { Dependencies } = bibliograph.plugins.access_admin;
    const plugins = this.context.get(bibliograph.plugins.access_admin.api.state.plugins);
    const id = this.plugins.getQxObject("list").getSelection()[0].getModel();
    const { name } = plugins.find(plugin => plugin.id === id);
    const others = enabled ?
      Dependencies.neededBy(plugins, id).filter(plugin => !plugin.enabled) :
      Dependencies.dependents(plugins, id).filter(({ status }) => status === "running");
    if (others.length) {
      const names = others.map(plugin => `• ${plugin.name}`).join("\n");
      const question = enabled ?
        this.tr("“%1” needs these plugins, which are switched off. Switch them on too?", name) :
        this.tr("These plugins need “%1”, and will be switched off with it. They return when you switch it on again.", name);
      if (!(await this.context.dialogs.confirm(`${question}\n\n${names}`, name))) {
        this.plugins.rebuild(); // Moves the switch back
        return;
      }
    }
    await this.#change("core.switch_plugin", { plugin: id, body: { enabled, with_needed: enabled } });
  }

  /**
   * Why a plugin does not run, if this is not simply because it was switched off
   *
   * @param {bibliograph.plugins.access_admin.Dependencies.PluginInfo[]} plugins
   * @param {bibliograph.plugins.access_admin.Dependencies.PluginInfo & {error: string}} plugin
   * @param {boolean} isOff
   * @returns {string}
   */
  #describeProblem(plugins, { id, needs, enabled, status, error }, isOff) {
    if (status === "failed") {
      return this.tr("It does not run: %1", error).toString();
    }
    if (status !== "blocked" || !enabled) {
      return "";
    }
    if (isOff) {
      const off = bibliograph.plugins.access_admin.Dependencies.neededBy(plugins, id).filter(plugin => !plugin.enabled);
      return this.tr("Switched off, because it needs: %1", off.map(({ name }) => name).join(", ")).toString();
    }
    const missing = needs.map(need => plugins.find(plugin => plugin.id === need) ?? { name: need, status: "missing" });
    const names = missing.filter(plugin => plugin.status !== "running").map(({ name }) => name).join(", ");
    return this.tr("It does not run, because these plugins are missing or do not run: %1", names).toString();
  }

  /**
   * @param {string} operation
   * @param {Record<string, unknown>} parameters
   * @returns {Promise<unknown>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.access_admin.api.actions.change)
  change(operation, parameters) {
    // The event of the server tells about the change
    return this.context.request(operation, parameters);
  }

  /**
   * Loads everything. If this happens several times at once, only the last answer counts, because an earlier one can be from
   * before the latest change
   *
   * @param {{set: Function}} helpers
   * @returns {Promise<void>} resolved when the last answer is shown
   */
  @bibliograph.annotation.handles(bibliograph.plugins.access_admin.api.actions.reload)
  reload({ set }) {
    const reloading = this.#load().then(
      loaded => (reloading === this.#reloading ? set(loaded) : this.#reloading),
      error => {
        if (reloading === this.#reloading) {
          throw error;
        }
        return this.#reloading;
      }
    );
    this.#reloading = reloading;
    return reloading;
  }

  /**
   * @returns {Promise<Record<string, unknown>>} the parts of the state that come from the server
   */
  async #load() {
    const overview = await this.context.request("overview");
    const isManager = this.context.get(bibliograph.api.state.libraries).some(({ right }) => right === "manage");
    const librarySettings = isManager || overview.is_admin ? await this.context.request("library_settings") : [];
    let plugins = [];
    if (overview.is_admin) {
      const [all, settings] = await Promise.all(["core.plugins", "plugin_settings"].map(operation => this.context.request(operation)));
      plugins = all.map(plugin => ({
        ...plugin,
        settings: settings.find(each => each.plugin === plugin.id) ?? null
      }));
    }
    return { overview, plugins, librarySettings };
  }

  // New entries

  /**
   * @returns {Promise<void>}
   */
  async addProject() {
    const name = await this.context.dialogs.prompt(this.tr("Name of the new project"));
    if (name) {
      this.projects.select((await this.#change("add_project", { body: { name } })).id);
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async addGroup() {
    const name = await this.context.dialogs.prompt(this.tr("Name of the new group"));
    if (name) {
      this.groups.select((await this.#change("add_group", { body: { name } })).id);
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async addUser() {
    const username = await this.context.dialogs.prompt(this.tr("Login name of the new user"));
    const password = username && (await this.#askForPassword());
    if (password) {
      this.users.select((await this.#change("add_user", { body: { username, password } })).id);
    }
  }

  /**
   * @param {string} [kind] ID of one of the kinds in the overview
   * @returns {Promise<void>}
   */
  async addLibrary(kind = "local") {
    const { kinds } = this.context.get(bibliograph.plugins.access_admin.api.state.overview);
    const caption = this.tr("New library: %1", this.#kindLabel(kinds.find(({ id }) => id === kind)));
    const name = await this.context.dialogs.prompt(this.tr("Name of the new library"), { caption });
    if (!name) {
      return;
    }
    // Accents are separate characters after `normalize`, so that they can be left out
    const letters = [...name.normalize("NFD").toLowerCase()].filter(letter => /[a-z0-9 _-]/.test(letter)).join("");
    const value = letters.split(" ").filter(Boolean).join("-").slice(0, 64);
    const id = await this.context.dialogs.prompt(
      this.tr("Permanent ID of the library: lower-case letters, digits, “-” and “_”"),
      { caption, value }
    );
    if (!id) {
      return;
    }
    this.libraries.select((await this.#change("add_library", { body: { id, name, kind } })).id);
  }

  // Libraries

  /**
   * @returns {Promise<void>}
   */
  async addOwnLibrary() {
    const name = await this.context.dialogs.prompt(this.tr("Name of the new library"));
    if (name) {
      const { id } = await this.#change("add_own_library", { body: { name } });
      await this.context.call(bibliograph.api.actions.openNewLibrary, id);
    }
  }

  /**
   * Shows who can reach a library, until the user closes the window
   *
   * @param {string} library
   * @param {string} name
   * @returns {Promise<void>}
   */
  async shareLibrary(library, name) {
    const sharing = await this.context.request("sharing", { library_id: library });
    this.#sharing?.view.cancel();
    const { username } = this.context.get(bibliograph.api.state.user);
    const setRole = async (person, role) => {
      if (role === "owner") {
        const question = this.tr("Hand the library “%1” over to %2? Then only the new owner can delete it or hand it over. The previous owner can still manage it.", name, person);
        if (!(await this.context.dialogs.confirm(question))) {
          view.showSharing(await this.context.request("sharing", { library_id: library }));
          return;
        }
      }
      // The event of the server tells about the change
      await this.#change("share_library", { library_id: library, body: { username: person, role } });
    };
    const view = new bibliograph.plugins.access_admin.ShareWindow({ name, username, setRole });
    const open = { library, view };
    this.#sharing = open;
    this.accessWindow.addOwnedQxObject(view, "share");
    view.showSharing(sharing);
    const stop = () => view.cancel();
    this.context.signal.addEventListener("abort", stop);
    await view.edit();
    this.context.signal.removeEventListener("abort", stop);
    if (this.#sharing === open) {
      this.#sharing = null;
    }
  }

  /**
   * Shows the present state in the window for sharing. It closes if the user may not see this any more
   *
   * @returns {Promise<void>}
   */
  async #showSharing() {
    const open = this.#sharing;
    if (open) {
      const sharing = await this.context.request("sharing", { library_id: open.library }).catch(() => null);
      if (this.#sharing === open) {
        if (sharing) {
          open.view.showSharing(sharing);
        } else {
          open.view.cancel();
        }
      }
    }
  }

  /**
   * @param {{id: string, name: string}} library
   * @returns {Promise<void>}
   */
  async renameLibrary({ id, name: value }) {
    const name = await this.context.dialogs.prompt(this.tr("New name of the library"), { value });
    if (name && name !== value) {
      await this.#change("rename_library", { library_id: id, body: { name } });
    }
  }

  /**
   * @param {{id: string, name: string}} library
   * @returns {Promise<void>}
   */
  async deleteLibrary({ id, name }) {
    const question = this.tr("This deletes the library “%1” with everything in it, for everybody, and cannot be undone. Enter the name of the library to confirm.", name);
    const answer = await this.context.dialogs.prompt(question);
    if (answer?.trim() === name) {
      await this.#change("delete_library", { library_id: id });
    } else if (answer !== null) {
      throw new Error(this.tr("This is not the name of the library. Nothing was deleted.").toString());
    }
  }

  // Fields

  /**
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {{id: string, name: string, username: string, email: string, is_admin: boolean, is_active: boolean,
   *   provider: string|null, may_create: boolean, is_waiting: boolean}} user
   */
  #buildUser(details, user) {
    if (user.is_waiting) {
      this.#buildNewUser(details, user);
      return;
    }
    details.addField("username", this.tr("Login name"), new qx.ui.basic.Label(user.username).set({ selectable: true }));
    const name = details.addField("name", this.tr("Name"), new qx.ui.form.TextField(user.name));
    const email = details.addField("email", this.tr("Email"), new qx.ui.form.TextField(user.email));
    const isAdmin = details.addField("is_admin", this.tr("Administrator"), new qx.ui.form.CheckBox());
    const isActive = details.addField("is_active", this.tr("May log in"), new qx.ui.form.CheckBox());
    isAdmin.setValue(user.is_admin);
    isActive.setValue(user.is_active);
    const mayCreate = details.addField("may_create", this.tr("May create libraries"), new qx.ui.form.CheckBox());
    mayCreate.setValue(user.may_create || user.is_admin);
    // Administrators may in any case
    isAdmin.bind("value", mayCreate, "enabled", { converter: value => !value });
    const save = this.#button(this.tr("Save"), () => {
      const body = {
        name: name.getValue() ?? "",
        email: email.getValue() ?? "",
        is_admin: isAdmin.getValue(),
        is_active: isActive.getValue(),
        ...(isAdmin.getValue() ? {} : { may_create: mayCreate.getValue() })
      };
      return this.#change("update_user", { user_id: user.id, body });
    });
    const password = this.#button(this.tr("New password …"), async () => {
      const value = await this.#askForPassword();
      if (value) {
        await this.#change("set_password", { user_id: user.id, body: { password: value } });
      }
    });
    details.addRow([{ id: "save", widget: save }, ...(user.provider ? [] : [{ id: "password", widget: password }])]);
    if (user.provider) {
      details.addHeading(this.tr("Name, email and password come from another system."));
    }
  }

  /**
   * Somebody who has created the account alone, for example with an account at another site
   *
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {{id: string, name: string, username: string, email: string}} user
   */
  #buildNewUser(details, { id, name, username, email }) {
    details.addHeading(this.tr("This user has created an account, and waits for your approval."));
    const label = text => new qx.ui.basic.Label(text).set({ selectable: true });
    details.addField("username", this.tr("Login name"), label(username));
    details.addField("name", this.tr("Name"), label(name));
    details.addField("email", this.tr("Email"), label(email || "–"));
    const decide = isApproved => this.#change("decide_about_user", { user_id: id, body: { is_approved: isApproved } });
    const approve = this.#button(this.tr("Approve"), () => decide(true));
    const refuse = this.#button(this.tr("Refuse"), async () => {
      if (await this.context.dialogs.confirm(this.tr("Refuse %1? The user stays in the list, but cannot log in.", qx.bom.String.escape(name)))) {
        await decide(false);
      }
    });
    details.addRow([{ id: "approve", widget: approve }, { id: "refuse", widget: refuse }]);
  }

  /**
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {{id: string, name: string, provider: string|null, members: Array<{username: string, name: string}>,
   *   usernames: string[]}} group
   */
  #buildGroup(details, group) {
    const { id, provider, members, usernames } = group;
    const setMember = (username, isMember) =>
      this.#change("set_group_member", { group_id: id, body: { username, is_member: isMember } });
    if (provider) {
      details.addHeading(this.tr("This group is kept up to date by another system."));
    } else {
      this.#addName(details, group, "rename_group", { group_id: id });
    }
    details.addHeading(this.tr("Members"));
    members.forEach(({ username, name }) => {
      const remove = this.#button(this.tr("Remove"), () => setMember(username, false));
      const label = new qx.ui.basic.Label(`${name} (${username})`).set({ width: 200 });
      details.addRow([{ widget: label }, ...(provider ? [] : [{ id: `remove-${username}`, widget: remove }])]);
    });
    if (!provider) {
      this.#addChooser(details, this.#enteredIn(id), usernames, username => setMember(username, true));
      const remove = async () => {
        if (await this.context.dialogs.confirm(this.tr("Delete the group “%1”?", group.name))) {
          await this.#change("delete_group", { group_id: id });
        }
      };
      details.addRow([{ id: "delete", widget: this.#button(this.tr("Delete group"), remove) }]);
    }
  }

  /**
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {{id: string, name: string, members: Array<{username: string, name: string, role: string}>,
   *   libraries: Array<{id: string, name: string, read_only: boolean}>, isAdmin: boolean, usernames: string[],
   *   all: Array<{id: string, name: string}>, withSettings: string[]}} project
   */
  #buildProject(details, project) {
    const { id, members, libraries, isAdmin, usernames, all, withSettings } = project;
    const setRole = (username, role) => this.#change("set_role", { project_id: id, body: { username, role } });
    const setLibrary = body => this.#change("set_library", { project_id: id, body });
    this.#addName(details, project, "rename_project", { project_id: id });

    details.addHeading(this.tr("Members"));
    members.forEach(({ username, name, role }) => {
      const roles = new qx.ui.form.SelectBox().set({ width: 120 });
      const labels = { viewer: this.tr("Viewer"), editor: this.tr("Editor"), manager: this.tr("Manager") };
      Object.entries(labels).forEach(([value, label]) => roles.add(new qx.ui.form.ListItem(label, null, value)));
      roles.setModelSelection([role]);
      roles.addListener("changeSelection", event => this.#attempt(() => setRole(username, event.getData()[0].getModel()), this.projects));
      details.addRow([
        { widget: new qx.ui.basic.Label(`${name} (${username})`).set({ width: 200 }) },
        { id: `role-${username}`, widget: roles },
        { id: `remove-${username}`, widget: this.#button(this.tr("Remove"), () => setRole(username, null)) }
      ]);
    });
    const entered = this.#enteredIn(id);
    this.#addChooser(details, entered, usernames, username => setRole(username, "viewer"));

    details.addHeading(this.tr("Libraries"));
    libraries.forEach(library => {
      const readOnly = new qx.ui.form.CheckBox(this.tr("Read-only")).set({ value: library.read_only });
      readOnly.addListener("changeValue", event =>
        this.#attempt(() => setLibrary({ library: library.id, read_only: event.getData() }), this.projects)
      );
      const remove = this.#button(this.tr("Remove"), () => setLibrary({ library: library.id, is_member: false }));
      const settings = this.#button(this.tr("Settings …"), () => this.openLibrarySettings(library.id, library.name));
      details.addRow([
        { widget: new qx.ui.basic.Label(library.name).set({ width: 200 }) },
        { id: `read-only-${library.id}`, widget: readOnly },
        { id: `remove-library-${library.id}`, widget: remove },
        ...(withSettings.includes(library.id) ? [{ id: `settings-${library.id}`, widget: settings }] : [])
      ]);
    });
    const others = all.filter(library => !libraries.some(present => present.id === library.id));
    if (others.length) {
      const chooser = new qx.ui.form.SelectBox().set({ width: 200 });
      others.forEach(library => chooser.add(new qx.ui.form.ListItem(library.name, null, library.id)));
      if (others.some(library => library.id === entered.library)) {
        chooser.setModelSelection([entered.library]);
      }
      chooser.addListener("changeSelection", event => (entered.library = event.getData()[0]?.getModel()));
      const add = this.#button(this.tr("Add"), () => setLibrary({ library: chooser.getSelection()[0].getModel() }));
      details.addRow([{ id: "library", widget: chooser }, { id: "add-library", widget: add }]);
    }
    if (isAdmin) {
      const remove = async () => {
        const question = this.tr("Delete the project “%1”? Its libraries stay, but the members may not reach them any more.", project.name);
        if (await this.context.dialogs.confirm(question)) {
          await this.#change("delete_project", { project_id: id });
        }
      };
      details.addHeading("");
      details.addRow([{ id: "delete", widget: this.#button(this.tr("Delete project"), remove) }]);
    }
  }

  /**
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {{id: string, name: string, kind: string, admin_only: boolean, owner: {username: string, name: string}|null,
   *   people: number, projects: number, kinds: Array<{id: string, label: string}>,
   *   settings: Array<bibliograph.plugins.access_admin.SettingsForm.Description & {plugin: string, plugin_name: string}>}} library
   */
  #buildLibrary(details, library) {
    const { id, settings } = library;
    // The plugin for this kind may be switched off
    const kind = library.kinds.find(each => each.id === library.kind) ?? { id: library.kind, label: library.kind };
    details.addField("id", this.tr("ID"), new qx.ui.basic.Label(id).set({ selectable: true }));
    details.addField("kind", this.tr("Type"), new qx.ui.basic.Label(this.#kindLabel(kind)));
    this.#addName(details, library, "rename_library", { library_id: id });
    if (!library.admin_only) {
      this.#addPeople(details, library);
    }
    this.#addLibrarySettings(details, settings);
    const remove = async () => {
      const question = this.tr("This deletes the library “%1” with everything in it, and cannot be undone. Enter the ID of the library to confirm.", library.name);
      const answer = await this.context.dialogs.prompt(question);
      if (answer === id) {
        await this.#change("delete_library", { library_id: id });
      } else if (answer !== null) {
        throw new Error(this.tr("This is not the ID of the library. Nothing was deleted.").toString());
      }
    };
    details.addHeading("");
    details.addRow([{ id: "delete", widget: this.#button(this.tr("Delete library …"), remove) }]);
  }

  /**
   * Adds who can reach a library
   *
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {{id: string, name: string, owner: {username: string, name: string}|null, people: number, projects: number}} library
   */
  #addPeople(details, { id, name, owner, people, projects }) {
    const changeOwner = this.#button(this.tr("Change …"), async () => {
      const username = await this.context.dialogs.prompt(this.tr("Login name of the new owner"), { value: owner?.username ?? "" });
      if (username && username !== owner?.username) {
        await this.#change("share_library", { library_id: id, body: { username, role: "owner" } });
      }
    });
    const ownerName = new qx.ui.basic.Label(owner ? `${owner.name} (${owner.username})` : this.tr("None")).set({ width: 250 });
    details.addRow([{ id: "owner", widget: ownerName }, { id: "change-owner", widget: changeOwner }], this.tr("Owner"));
    const counts = [
      people && this.trn("1 user", "%1 users", people, people),
      projects && this.trn("1 project", "%1 projects", projects, projects)
    ].filter(Boolean);
    const shared = new qx.ui.basic.Label(counts.join(", ") || this.tr("Nobody")).set({ width: 250 });
    const share = this.#button(this.tr("Share …"), () => this.shareLibrary(id, name));
    details.addRow([{ id: "shared", widget: shared }, { id: "share", widget: share }], this.tr("Shared with"));
    details.addText(this.tr("Administrators can open a library only if it is shared with them, too."), 1);
  }

  /**
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {Array<bibliograph.plugins.access_admin.SettingsForm.Description & {library: string, plugin: string, plugin_name: string}>} settings
   */
  #addLibrarySettings(details, settings) {
    for (const each of settings) {
      const parameters = { library_id: each.library, plugin: each.plugin };
      this.#addSettings(details, `settings-${each.plugin}`, each.plugin_name, each, "change_library_settings", parameters);
    }
  }

  /**
   * Shows the settings of a library that its managers can change
   *
   * @param {string} id
   * @param {string} name
   */
  openLibrarySettings(id, name) {
    const settings = this.context.get(bibliograph.plugins.access_admin.api.state.librarySettings);
    const details = this.settingsWindow.getQxObject("details");
    details.clear();
    this.#addLibrarySettings(details, settings.filter(each => each.library === id && each.for_managers));
    this.settingsWindow.setCaption(this.tr("Settings of “%1”", name));
    this.settingsWindow.open();
  }

  /** @returns {bibliograph.Window} for {@link #openLibrarySettings} */
  #createSettingsWindow() {
    const window = new bibliograph.Window().set({
      layout: new qx.ui.layout.Grow(),
      width: 600,
      height: 420,
      showMinimize: false,
      contentPadding: 10
    });
    window.addListener("appear", () => window.center());
    this.context.onStop(() => window.destroy());
    const details = new bibliograph.plugins.access_admin.Details();
    window.add(new qx.ui.container.Scroll(details));
    window.addOwnedQxObject(details, "details");
    return window;
  }

  /**
   * @param {bibliograph.plugins.access_admin.PluginPane} pane
   * @param {bibliograph.plugins.access_admin.PluginPane.Description & {has_readme: boolean,
   *   secrets: Array<{id: string, labels: Record<string, string>, stored: boolean}>,
   *   settings: bibliograph.plugins.access_admin.SettingsForm.Description|null}} plugin
   */
  #showPlugin(pane, plugin) {
    const { id, secrets, settings } = plugin;
    pane.showPlugin(plugin);
    // What the user is entering stays when the plugin is switched on or off
    const shown = Plugin.#stateOf(id, secrets, settings);
    if (shown !== this.shownSettings) {
      this.shownSettings = shown;
      this.#showPluginSettings(pane, plugin);
    }
    this.#attempt(() => this.#showReadme(pane, plugin));
  }

  /**
   * @param {string} id of the plugin
   * @param {Array<{id: string, stored: boolean}>} secrets
   * @param {bibliograph.plugins.access_admin.SettingsForm.Description|null} settings
   * @returns {string} differs if the form has to show something else
   */
  static #stateOf(id, secrets, settings) {
    return JSON.stringify([id, secrets, settings && { ...settings, changed: [...settings.changed].sort() }]);
  }

  /**
   * @param {bibliograph.plugins.access_admin.PluginPane} pane
   * @param {{id: string, secrets: Array<{id: string, labels: Record<string, string>, stored: boolean}>,
   *   settings: bibliograph.plugins.access_admin.SettingsForm.Description|null}} plugin
   */
  #showPluginSettings(pane, { id, secrets, settings }) {
    const details = pane.getQxObject("settings");
    pane.setFooter(null);
    details.clear();
    if (settings) {
      const form = this.#createForm(settings, "change_plugin_settings", { plugin: id }, { hasFooter: true });
      form.getQxObject("save").setAppearance("primary-button");
      // The form shows this already. Creating it again would remove what the user has entered since then
      let settled = this.shownSettings;
      form.addListener("settled", () => {
        if (this.shownSettings === settled) {
          this.shownSettings = settled = Plugin.#stateOf(id, secrets, form.getSettings());
        }
      });
      details.addWide("form", form);
      pane.setFooter(form.hasButtons() ? form.getQxObject("buttons") : null);
    }
    if (secrets.length) {
      details.addHeading(this.tr("Passwords and keys"));
    }
    for (const service of secrets) {
      const change = () => this.context.call(bibliograph.plugins.preferences.api.actions.changeSecret, service);
      const state = new qx.ui.basic.Label(service.stored ? this.tr("Stored") : this.tr("Not stored"));
      details.addRow(
        [{ widget: state }, { id: `secret-${service.id}`, widget: this.#button(this.tr("Change …"), change) }],
        bibliograph.api.localize(service.labels)
      );
      details.addText(bibliograph.api.localize(service.description));
    }
    if (!settings && !secrets.length) {
      // Settings are known only while the plugin runs
      details.addText(this.tr("This plugin has no settings, or it is switched off."));
    }
  }

  /**
   * Loads the README when another plugin is selected
   *
   * @param {bibliograph.plugins.access_admin.PluginPane} pane
   * @param {{id: string, has_readme: boolean}} plugin
   * @returns {Promise<void>}
   */
  async #showReadme(pane, { id, has_readme: exists }) {
    if (id === this.shownReadme) {
      return;
    }
    this.shownReadme = id;
    const view = pane.getQxObject("readme");
    view.showContent("");
    try {
      const html = exists ? (await this.context.request("core.plugin_readme", { plugin: id })).html : null;
      if (id === this.shownReadme) {
        view.showContent(html ?? qx.bom.String.escape(this.tr("This plugin has no README.").toString()));
      }
    } catch (error) {
      if (id === this.shownReadme) {
        this.shownReadme = null; // Try again next time
      }
      throw error;
    }
  }

  /**
   * Adds the settings of a plugin, for the whole installation or for a library
   *
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {string} id object ID of the form
   * @param {string} title
   * @param {bibliograph.plugins.access_admin.SettingsForm.Description} settings
   * @param {string} operation ID of the route that stores them. There are also routes that begin with `check_` instead of
   *   `change_`
   * @param {Record<string, string>} parameters of these routes
   */
  #addSettings(details, id, title, settings, operation, parameters) {
    // Lists have a heading of their own
    if (settings.fields.some(({ kind }) => kind !== "list")) {
      details.addHeading(title);
    }
    details.addWide(id, this.#createForm(settings, operation, parameters));
  }

  /**
   * @param {bibliograph.plugins.access_admin.SettingsForm.Description} settings
   * @param {string} operation see {@link #addSettings}
   * @param {Record<string, string>} parameters
   * @param {{hasFooter?: boolean}} [options] of the form
   * @returns {bibliograph.plugins.access_admin.SettingsForm} its buttons store what the user has entered
   */
  #createForm(settings, operation, parameters, options) {
    const listHandlers = field => ({
      save: async value => {
        await this.#change(operation, { ...parameters, body: { [field]: value } });
        await this.plugins.keepDetails(() => this.update());
      },
      lookUp: values => this.context.request("look_up_entry", { ...parameters, field, body: { values } }),
      tryOut: (values, text) => this.context.request("try_entry", { ...parameters, field, body: { values, text } }),
      attempt: run => this.#attempt(run)
    });
    const form = new bibliograph.plugins.access_admin.SettingsForm(settings, listHandlers, options);
    const save = async () => {
      const changes = form.getChanges();
      await this.#change(operation, { ...parameters, body: changes });
      form.settle(changes);
      await this.update();
    };
    const check = async () => {
      await save();
      const { message } = await this.context.request(operation.replace("change_", "check_"), parameters);
      // A plugin can have found something new to choose from
      await this.update();
      await this.context.dialogs.alert(message);
    };
    this.#onExecute(form.getQxObject("save"), save);
    this.#onExecute(form.getQxObject("check"), check);
    return form;
  }

  // Helpers

  /**
   * @param {Record<string, bibliograph.plugins.access_admin.Section>} sections by their object IDs. A single one has no tab
   * @param {qx.ui.tabview.TabView} [tabs] will contain the sections
   * @returns {bibliograph.Window}
   */
  #createWindow(sections, tabs = new qx.ui.tabview.TabView()) {
    const window = new bibliograph.Window().set({
      layout: new qx.ui.layout.Grow(),
      width: 900,
      height: 600,
      showMinimize: false,
      contentPadding: 10
    });
    window.addListenerOnce("appear", () => window.center());
    window.add(tabs);
    for (const [id, section] of Object.entries(sections)) {
      tabs.add(section);
      window.addOwnedQxObject(section, id);
    }
    if (Object.keys(sections).length < 2) {
      tabs.getChildControl("bar").exclude();
    }
    this.context.onStop(() => window.destroy());
    return window;
  }

  /**
   * @param {string} label also the title of the window
   * @param {string} icon
   * @param {bibliograph.Window} window
   * @returns {qx.ui.menu.Button} opens the window
   */
  #createEntry(label, icon, window) {
    const execute = () => {
      window.setCaption(label);
      window.open();
    };
    return new qx.ui.menu.Button(null, null, this.context.command({ label, icon, execute }));
  }

  /**
   * Adds a field for the name with a button to save it
   *
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {{name: string}} entry
   * @param {string} operation
   * @param {Record<string, string>} parameters
   */
  #addName(details, entry, operation, parameters) {
    const name = new qx.ui.form.TextField(entry.name).set({ width: 250 });
    const save = this.#button(this.tr("Save"), () =>
      this.#change(operation, { ...parameters, body: { name: name.getValue() ?? "" } })
    );
    details.addRow([{ id: "name", widget: name }, { id: "save", widget: save }], this.tr("Name"));
  }

  /**
   * The fields of a project or group are created again when somebody else adds a user or library. What was entered stays
   *
   * @param {string} entry ID of the project or group
   * @returns {{entry: string, username?: string, library?: string}} to be changed when the user enters something
   */
  #enteredIn(entry) {
    if (this.#entered.entry !== entry) {
      this.#entered = { entry };
    }
    return this.#entered;
  }

  /**
   * Adds a field for a login name with a button to add that user
   *
   * @param {bibliograph.plugins.access_admin.Details} details
   * @param {{username?: string}} entered see {@link #enteredIn}
   * @param {string[]} usernames suggestions
   * @param {(username: string) => Promise<unknown>} run
   */
  #addChooser(details, entered, usernames, run) {
    const field = new qx.ui.form.ComboBox().set({ width: 200, placeholder: this.tr("Login name") });
    usernames.forEach(username => field.add(new qx.ui.form.ListItem(username)));
    field.setValue(entered.username ?? "");
    field.getChildControl("textfield").setLiveUpdate(true);
    field.addListener("changeValue", event => (entered.username = event.getData() ?? ""));
    const add = this.#button(this.tr("Add"), async () => {
      const username = field.getValue() ?? "";
      // The fields can be created again before the answer comes
      entered.username = "";
      try {
        await run(username);
      } catch (error) {
        entered.username = username;
        throw error;
      }
    });
    details.addRow([{ id: "username", widget: field }, { id: "add-user", widget: add }]);
  }

  /**
   * @param {{id: string, label: string}} kind
   * @returns {string}
   */
  #kindLabel({ id, label }) {
    return id === "local" ? "Bibliograph" : label;
  }

  /**
   * @returns {Promise<string|null>}
   */
  #askForPassword() {
    return this.context.dialogs.prompt(this.tr("New password, at least 8 characters"), { password: true });
  }

  /**
   * @param {string} operation
   * @param {Record<string, unknown>} parameters
   * @returns {Promise<{id: string}|null>}
   */
  #change(operation, parameters) {
    return this.context.call(bibliograph.plugins.access_admin.api.actions.change, operation, parameters);
  }

  /**
   * @param {string} label
   * @param {() => unknown} execute
   * @returns {qx.ui.form.Button}
   */
  #button(label, execute) {
    const button = new qx.ui.form.Button(label);
    this.#onExecute(button, execute);
    return button;
  }

  /**
   * @param {qx.ui.form.Button} button
   * @param {() => unknown} execute may be asynchronous. Errors are shown
   */
  #onExecute(button, execute) {
    button.addListener("execute", () => this.#attempt(execute));
  }

  /**
   * Runs something that the user has started, and shows errors
   *
   * @param {() => unknown} run
   * @param {bibliograph.plugins.access_admin.Section} [section] shows again what is stored if there was an error
   * @returns {Promise<void>}
   */
  async #attempt(run, section) {
    try {
      await run();
    } catch (error) {
      if (!this.context.signal.aborted) {
        section?.rebuild();
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
