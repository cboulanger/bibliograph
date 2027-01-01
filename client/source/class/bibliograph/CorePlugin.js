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

  /** Whether a link has led a visitor to a library that is not public */
  #wasRefused = false;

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
   * @param {{username: string, password: string, connect?: boolean}|{guest: true}|{external: string}|
   *   {account: {username: string, name: string, email: string}}|undefined} credentials
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.login)
  async login(credentials, { set }) {
    if (credentials?.external) {
      // The other site leads back to the same place in the application
      const body = { back: window.location.hash };
      const { address } = await this.context.request("begin_external_login", { provider: credentials.external, body });
      window.location.assign(address);
      return;
    }
    // Without credentials: continue the session of the cookie, if there is one
    const [operation, parameters] = !credentials ? ["session"] :
      credentials.guest ? ["login_guest"] :
      credentials.account ? ["create_account", { body: credentials.account }] : ["login", { body: credentials }];
    const session = await this.context.request(operation, parameters);
    if (session.arrival?.problem) {
      await this.context.request("forget_external_login"); // It is shown once
    }
    const { state } = bibliograph.api;
    // Whoever has just worked with an account wants to go on with it
    const hasEnded = !session.user && Boolean(this.context.get(state.user));
    const loginWanted = !session.user && (hasEnded || Boolean(session.arrival) || this.context.get(state.loginWanted));
    // Nothing is open behind the login page, so that members start with a library of their own
    set({ ...this.#read(session), ...(loginWanted ? { libraries: [], projects: [] } : {}), loginWanted });
  }

  /**
   * @param {{user: Record<string, unknown>|null, login_message: string, guest_notice: Record<string, string>|null,
   *   login_ways: Array<{id: string, name: string}>, arrival: {site: string, username: string, problem: string,
   *   new_users: string, is_waiting: boolean}|null,
   *   libraries: Array<{id: string, name: string, right: string}>, projects: Array<{id: string, name: string, libraries: string[]}>,
   *   public: {title: string, libraries: Array<{id: string, name: string, right: string}>}|null}} session
   * @returns {Record<string, unknown>} the state that belongs to it
   */
  #read(session) {
    const open = session.public?.libraries ?? [];
    // The server supplies these groups too, for libraries that the user reaches without a project
    const { OWN, SHARED, ADMINISTRATION } = bibliograph.api;
    const names = { [OWN]: this.tr("My libraries"), [SHARED]: this.tr("Shared with me"), [ADMINISTRATION]: this.tr("Administration") };
    const projects = session.projects.map(project => ({ ...project, name: String(names[project.id] ?? project.name) }));
    if (open.length) {
      const name = session.public.title || this.tr("Public libraries").toString();
      projects.push({ id: "public", name, libraries: open.map(({ id }) => id) });
    }
    return {
      user: session.user,
      publicAccess: session.public,
      libraries: [...session.libraries, ...open],
      projects,
      loginMessage: session.login_message,
      guestNotice: session.guest_notice,
      loginWays: session.login_ways,
      arrival: session.arrival
    };
  }

  /**
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.logout)
  async logout({ set }) {
    await this.context.request("logout");
    set({ user: null, publicAccess: null, libraries: [], projects: [] });
    // An administrator may have changed what is there without an account
    set(this.#read(await this.context.request("session")));
  }

  /**
   * Shows the normal login page again, after the user has come back from another site
   *
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.forgetArrival)
  async forgetArrival({ set }) {
    await this.context.request("forget_external_login");
    set({ arrival: null });
  }

  /**
   * @param {string|undefined} message
   * @param {{set: Function}} helpers
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.openLogin)
  openLogin(message, { set }) {
    if (!this.context.get(bibliograph.api.state.user)) {
      this.#application.getQxObject("login").showMessage(message ?? "");
      set({ loginWanted: true });
    }
  }

  /**
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.leaveLogin)
  async leaveLogin({ set }) {
    if (this.#wasRefused) {
      // The address would lead to the login page again
      this.#wasRefused = false;
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    set({ ...this.#read(await this.context.request("session")), loginWanted: false });
  }

  /**
   * @param {string} id
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.openLibrary)
  async openLibrary(id, { set }) {
    if (!this.context.get(bibliograph.api.state.libraries).some(library => library.id === id)) {
      if (this.context.isVisitor) {
        const message = this.tr("This library is not public. Log in to open it.").toString();
        this.#wasRefused = true;
        await this.context.call(bibliograph.api.actions.openLogin, message);
        throw new Error(message);
      }
      throw new Error(this.tr("There is no such library, or you have no access to it").toString());
    }
    set({ library: id });
  }

  /**
   * @param {string} id
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.api.actions.openNewLibrary)
  async openNewLibrary(id) {
    const { login, openLibrary } = bibliograph.api.actions;
    await this.context.call(login);
    await this.context.call(openLibrary, id);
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
   * @param {{user: Record<string, unknown>|null, publicAccess: {libraries: object[]}|null, loginWanted: boolean}} state
   * @returns {boolean}
   */
  @bibliograph.annotation.computed(bibliograph.api.state.visitor, [
    bibliograph.api.state.user,
    bibliograph.api.state.publicAccess,
    bibliograph.api.state.loginWanted
  ])
  isVisitor({ user, publicAccess, loginWanted }) {
    return !user && !loginWanted && Boolean(publicAccess?.libraries.length);
  }

  /**
   * @param {{user: Record<string, unknown>|null, visitor: boolean}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.user, bibliograph.api.state.visitor)
  switchUser({ user, visitor }) {
    this.#application.showUser(user, visitor);
  }

  /**
   * @param {{publicAccess: {offers_login: boolean, imprint: string, privacy: string, libraries: object[]}|null, visitor: boolean}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.publicAccess, bibliograph.api.state.visitor)
  showPublicAccess({ publicAccess, visitor }) {
    this.#application.showPublicAccess(publicAccess, visitor);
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
   * @param {{loginWays: Array<{id: string, name: string}>, arrival: {site: string, username: string, problem: string,
   *   new_users: string, is_waiting: boolean}|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.loginWays, bibliograph.api.state.arrival)
  showLoginWays({ loginWays, arrival }) {
    this.#application.getQxObject("login").showWays(loginWays, arrival);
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
