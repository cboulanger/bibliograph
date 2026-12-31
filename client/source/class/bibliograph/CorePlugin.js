/**
 * The part of the core that works like a plugin: the session and the choice of the library.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/application-exit.png)
 */
@qx.define.Class()
class CorePlugin extends bibliograph.Plugin {
  static state = bibliograph.api.state;

  /** @type {bibliograph.Application} */
  #application;

  /**
   * @param {bibliograph.Context} context
   * @param {bibliograph.Application} application
   */
  constructor(context, application) {
    super(context);
    this.#application = application;
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, section: string}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.userMenu)
  logoutButton() {
    const command = this.context.command({
      label: this.tr("Log out"),
      icon: "icon/16/actions/application-exit.png",
      execute: () => this.context.call(bibliograph.api.actions.logout)
    });
    return [{ id: "logout", widget: new qx.ui.menu.Button(null, null, command), section: "session" }];
  }

  /**
   * @param {{username: string, password: string}|{guest: true}|undefined} credentials
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.login)
  async login(credentials, { set }) {
    // Without credentials: continue the session of the cookie, if there is one
    const [operation, parameters] = !credentials ? ["session"] :
      credentials.guest ? ["login_guest"] : ["login", { body: credentials }];
    const session = await this.context.request(operation, parameters);
    set({
      user: session.user,
      libraries: session.libraries,
      // The server supplies this one for administrators, with the libraries that nobody else can open
      projects: session.projects.map(project =>
        project.id === "administration" ? { ...project, name: this.tr("Administration").toString() } : project
      ),
      loginMessage: session.login_message,
      guestNotice: session.guest_notice
    });
  }

  /**
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.logout)
  async logout({ set }) {
    await this.context.request("logout");
    set({ user: null, libraries: [], projects: [] });
    // An administrator may have changed this in the meantime
    const session = await this.context.request("session");
    set({ loginMessage: session.login_message, guestNotice: session.guest_notice });
  }

  /**
   * @param {string} id
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.openLibrary)
  openLibrary(id, { set }) {
    if (!this.context.get(bibliograph.api.state.libraries).some(library => library.id === id)) {
      throw new Error(this.tr("There is no such library, or you have no access to it").toString());
    }
    set({ library: id });
  }

  /**
   * @param {"system"|"light"|"dark"} choice
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.setColorScheme)
  setColorScheme(choice) {
    this.#application.setColorScheme(choice);
  }

  /**
   * The first library is open until the user chooses another one. That one stays open if the list of libraries changes
   *
   * @param {{libraries: Array<{id: string}>}} state
   * @returns {string|null}
   */
  @bibliograph.annotation.computed(bibliograph.api.state.library, [bibliograph.api.state.libraries], { editable: true })
  firstLibrary({ libraries }) {
    const open = this.context.get(bibliograph.api.state.library);
    return libraries.some(({ id }) => id === open) ? open : libraries[0]?.id ?? null;
  }

  /**
   * @param {{libraries: Array<{id: string, right: string}>, library: string|null}} state
   * @returns {string|null}
   */
  @bibliograph.annotation.computed(bibliograph.api.state.right, [bibliograph.api.state.libraries, bibliograph.api.state.library])
  rightToLibrary({ libraries, library }) {
    return libraries.find(({ id }) => id === library)?.right ?? null;
  }

  /**
   * @param {{user: Record<string, unknown>|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.user)
  switchUser({ user }) {
    this.#application.showUser(user);
  }

  /**
   * @param {{loginMessage: string}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.loginMessage)
  showLoginMessage({ loginMessage }) {
    this.#application.getQxObject("login").showNotice(loginMessage);
  }

  /**
   * @param {{guestNotice: Record<string, string>|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.guestNotice)
  showGuestLogin({ guestNotice }) {
    this.#application.getQxObject("login").showGuestLogin(guestNotice);
  }

  /**
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.api.events.pluginsChanged)
  async updatePlugins() {
    await this.#application.updatePlugins();
  }

  /**
   * @param {{job: bibliograph.io.Jobs.Job & {job_id: string}}} event
   */
  @bibliograph.annotation.on(bibliograph.api.events.jobChanged)
  updateJob({ job }) {
    this.#application.getJobs().update(job);
  }

  /** Changes of the plugins may have been missed while there was no connection */
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async checkPlugins() {
    this.#application.getJobs().askAgain();
    await this.#application.updatePlugins();
  }
}
