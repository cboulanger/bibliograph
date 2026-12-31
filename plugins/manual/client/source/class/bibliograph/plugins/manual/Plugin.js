/** The client side: the button in the toolbar, and what the window with the manual does */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** Setting with the page, the place and the size of the window */
  static WINDOW = "manual.window";

  /** Milliseconds without a change before the window is remembered */
  static DELAY = 1000;

  #history = new bibliograph.plugins.manual.History();

  /** @type {string[]|null} paths of the pages, null before the first use */
  #pages = null;

  /** @type {string|null} path of the page that is visible */
  #page = null;

  /** @type {string[]} words of the last search */
  #words = [];

  /** @type {string} what is highlighted on the visible page */
  #highlighted = "";

  /** Counts the requests, because an answer can come after that of a later one */
  #requests = { page: 0, find: 0 };

  /** @type {number} */
  #timer = 0;

  /**
   * @returns {Array<{id: string, widget: qx.ui.toolbar.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.toolbarEnd)
  button() {
    const manual = new bibliograph.plugins.manual.ManualWindow();
    this.window = manual;
    this.context.onStop(() => {
      window.clearTimeout(this.#timer);
      manual.destroy();
    });
    const { actions } = bibliograph.plugins.manual.api;
    const handlers = {
      openPage: ({ page, anchor, isResult }) => this.#show(page, anchor, isResult ? this.#words : []),
      go: steps => this.#go(steps),
      find: text => this.#find(text),
      copy: ({ text, anchor }) => this.#copy(text ?? this.#getAddress(anchor))
    };
    Object.entries(handlers).forEach(([name, handle]) => {
      manual.addListener(name, event => this.#attempt(() => handle(event.getData())));
    });
    ["move", "resize", "close"].forEach(type => manual.addListener(type, () => this.#remember()));
    const open = this.context.command({
      label: this.tr("Manual"),
      icon: "@BootstrapIcons/question-circle/16",
      shortcut: "F1",
      execute: () => this.context.call(actions.open, {})
    });
    const button = new qx.ui.toolbar.Button(null, null, open).set({ showFeatures: "icon", toolTipText: this.tr("Manual") });
    button.addOwnedQxObject(manual, "window");
    return [{ id: "manual", widget: button, order: 10 }];
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.splitpane.Pane}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.layout)
  layout() {
    return [{ id: "manual.panes", widget: this.window.getQxObject("panes") }];
  }

  /** Opens the page in the address of the application, now and when the address changes */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchAddress() {
    const open = () => {
      const { Address } = bibliograph.plugins.manual;
      // The user goes on to other pages, so the address would soon be wrong
      const value = bibliograph.api.takeFromAddress(Address.NAME);
      const place = value === null ? null : Address.parse(value);
      if (place) {
        this.#attempt(() => this.context.call(bibliograph.plugins.manual.api.actions.open, place));
      }
    };
    window.addEventListener("hashchange", open, { signal: this.context.signal });
    open();
  }

  /**
   * @param {{page?: string, anchor?: string}} place
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.manual.api.actions.open)
  async open({ page, anchor = "" } = {}) {
    if (!this.window.isVisible() && !this.window.isDetached()) {
      const { state, actions } = bibliograph.plugins.preferences.api;
      if (!this.context.get(state.loaded)) {
        // Otherwise nobody knows yet where the window was
        await this.context.call(actions.reload);
      }
      this.#placeWindow();
      // Plugins may have been switched on or off since
      await this.#loadContents();
    }
    this.window.open();
    const remembered = this.#page ?? this.#getRemembered().page;
    const known = this.#pages.includes(remembered) ? remembered : this.#pages[0];
    if (page || known !== this.#page) {
      await this.#show(page ?? known, anchor);
    }
  }

  /** The texts of the pages depend on the language */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.values)
  async changeLanguage() {
    if (this.#pages && this.#language !== Plugin.#getLanguage()) {
      this.#attempt(async () => {
        await this.#loadContents();
        if (this.#page) {
          await this.#load(this.#page);
        }
      });
    }
  }

  /** @type {string} language of what is visible */
  #language = "";

  /** @returns {string} */
  static #getLanguage() {
    return qx.locale.Manager.getInstance().getLanguage();
  }

  /**
   * @returns {Promise<void>}
   */
  async #loadContents() {
    this.#language = Plugin.#getLanguage();
    const { version, pages } = await this.context.request("contents", { language: this.#language });
    this.#pages = pages.map(({ path }) => path);
    this.window.showContents(version, pages);
    if (this.#headings) {
      this.window.getQxObject("contents").showOpenPage(this.#page, this.#headings);
    }
  }

  /** @type {bibliograph.plugins.manual.ContentsTree.Heading[]|null} of the visible page */
  #headings = null;

  /**
   * Shows a page as the next one of the history
   *
   * @param {string} page
   * @param {string} anchor
   * @param {string[]} [words] to highlight
   * @returns {Promise<void>}
   */
  async #show(page, anchor, words = []) {
    const view = this.window.getQxObject("page");
    const scrollTop = view.getScrollTop();
    if (await this.#load(page, words)) {
      this.#history.leave(scrollTop);
      this.#history.add(page, anchor);
      view.scrollToAnchor(anchor);
      this.#showSteps();
    }
  }

  /**
   * @param {number} steps
   * @returns {Promise<void>}
   */
  async #go(steps) {
    const view = this.window.getQxObject("page");
    this.#history.leave(view.getScrollTop());
    const place = this.#history.go(steps);
    this.#showSteps();
    if (place && (await this.#load(place.page))) {
      view.setScrollTop(place.scrollTop ?? 0);
    }
  }

  /** Shows whether the user can go back and forward */
  #showSteps() {
    this.window.showSteps(this.#history.canGoBack, this.#history.canGoForward);
  }

  /**
   * Shows a page, if it is not visible already
   *
   * @param {string} page
   * @param {string[]} [words] to highlight
   * @returns {Promise<boolean>} false if the user has chosen another page meanwhile
   */
  async #load(page, words = []) {
    const request = ++this.#requests.page;
    const shown = JSON.stringify([page, words, this.#language]);
    if (shown === this.#highlighted) {
      return true;
    }
    const content = await this.context.request("page", { path: page, language: this.#language });
    const paths = [...content.html.matchAll(/ data-image="([^"]*)"/g)].map(([, path]) => path);
    const images = new Map();
    for (const path of paths) {
      images.set(path, await this.context.address("image", { path }));
    }
    if (request !== this.#requests.page) {
      return false;
    }
    this.#page = page;
    this.#headings = content.headings;
    this.#highlighted = shown;
    this.window.showPage(content, words, path => images.get(path) ?? "");
    this.#remember();
    return true;
  }

  /**
   * @param {string} text
   * @returns {Promise<void>}
   */
  async #find(text) {
    const request = ++this.#requests.find;
    const { words, sections } = await this.context.request("find", { text, language: this.#language });
    if (request === this.#requests.find) {
      this.#words = words;
      this.window.showResults(sections, words);
    }
  }

  /**
   * @param {string} anchor of the visible page
   * @returns {string} complete address of a heading
   */
  #getAddress(anchor) {
    const { origin, pathname } = window.location;
    return origin + pathname + bibliograph.plugins.manual.Address.format(this.#page, anchor);
  }

  /**
   * The clipboard belongs to the window with the focus. Without HTTPS, browsers do not offer it
   *
   * @param {string} text
   * @returns {Promise<void>}
   */
  async #copy(text) {
    const { clipboard } = this.window.getDetachedWindow()?.getNativeWindow()?.navigator ?? navigator;
    if (clipboard) {
      await clipboard.writeText(text);
    } else {
      await this.context.dialogs.alert(text);
    }
  }

  /**
   * @returns {{page?: string, left?: number, top?: number, width?: number, height?: number}}
   */
  #getRemembered() {
    return this.context.get(bibliograph.plugins.preferences.api.state.values)[Plugin.WINDOW] ?? {};
  }

  /** Gives the window the place and the size that it had before, if they fit into the application */
  #placeWindow() {
    const { left, top, width, height } = this.#getRemembered();
    const space = qx.core.Init.getApplication().getRoot().getBounds();
    const isPlaced = [left, top, width, height].every(Number.isFinite) && left >= 0 && top >= 0;
    if (isPlaced && left + width <= space.width && top + height <= space.height) {
      this.window.set({ width, height });
      this.window.moveTo(left, top);
    } else {
      this.window.set({ width: Math.min(900, space.width - 40), height: Math.min(640, space.height - 40) });
      this.window.center();
    }
  }

  /** Stores the page, the place and the size, after the last of several changes */
  #remember() {
    window.clearTimeout(this.#timer);
    this.#timer = window.setTimeout(() => this.#attempt(async () => {
      const { preferences } = bibliograph.plugins;
      const bounds = this.window.isDetached() || this.window.isMaximized() ? null : this.window.getBounds();
      const value = { ...this.#getRemembered(), ...bounds, page: this.#page };
      if (this.#page && !qx.lang.Object.equals(value, this.#getRemembered())) {
        await this.context.call(preferences.api.actions.set, { [Plugin.WINDOW]: value });
      }
    }), Plugin.DELAY);
  }

  /**
   * Shows errors to the user
   *
   * @param {() => unknown} execute may be asynchronous
   * @returns {Promise<void>}
   */
  async #attempt(execute) {
    try {
      await execute();
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }
}
