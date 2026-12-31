/**
 * The toolbar at the upper edge. At the left are the buttons of plugins for common actions and the menu "Library", at the
 * right widgets of plugins, and the menus for administrators and for the user. If the window is too narrow, the buttons show
 * only their icons, and their labels as tooltips.
 *
 * Object IDs: `library`, `end`, `admin` and `user`, which own the contributions of plugins, and those of the buttons of
 * plugins. `login` replaces `user` for visitors without an account.
 *
 * @asset(qx/icon/${qx.icontheme}/16/apps/preferences-security.png)
 */
@qx.define.Class()
class Toolbar extends qx.ui.toolbar.ToolBar {
  /** @type {qx.ui.toolbar.Part} */
  #buttons = new qx.ui.toolbar.Part();

  /** @type {qx.ui.container.SlideBar} has arrows at its ends if even the icons do not fit into the window */
  #bar = new qx.ui.container.SlideBar();

  #root = qx.core.Init.getApplication().getRoot();
  #onWindowResize = () => this.#fitLater();
  #timer = 0;
  #isFitting = false;

  constructor() {
    super();
    this.#bar.add(this.#buttons);
    this.#bar.add(this.getQxObject("library"));
    this.add(this.#bar, { flex: 1 });
    const others = ["end", "admin", "user", "login"].map(id => this.getQxObject(id));
    others.forEach(widget => this.add(widget));
    // Also if a plugin is switched on or off, or with another language
    [this, this.#buttons, ...others].forEach(widget => widget.addListener("resize", () => this.#fitLater()));
    // The toolbar keeps its smallest width if the window becomes even narrower
    this.#root.addListener("resize", this.#onWindowResize);
  }

  destruct() {
    window.clearTimeout(this.#timer);
    if (!this.#root.isDisposed()) {
      this.#root.removeListener("resize", this.#onWindowResize);
    }
  }

  /** @returns {qx.ui.toolbar.Part} contains the buttons of plugins, which the toolbar owns */
  getButtons() {
    return this.#buttons;
  }

  /** @returns {qx.ui.toolbar.MenuButton} has what concerns the open library */
  @qx.define.Object()
  library() {
    return new qx.ui.toolbar.MenuButton(this.tr("Library"), "@BootstrapIcons/collection/16", new qx.ui.menu.Menu());
  }

  /** @returns {qx.ui.container.Composite} widgets of plugins */
  @qx.define.Object()
  end() {
    return new qx.ui.container.Composite(new qx.ui.layout.HBox(5).set({ alignY: "middle" })).set({ padding: [0, 5] });
  }

  /** @returns {qx.ui.toolbar.MenuButton} configuration and maintenance of the whole application */
  @qx.define.Object()
  admin() {
    return new qx.ui.toolbar.MenuButton(this.tr("Admin"), "icon/16/apps/preferences-security.png", new qx.ui.menu.Menu());
  }

  /** @returns {qx.ui.toolbar.MenuButton} the name of the user. Its menu has what concerns the user */
  @qx.define.Object()
  user() {
    return new qx.ui.toolbar.MenuButton(null, "@BootstrapIcons/person/16", new qx.ui.menu.Menu());
  }

  /** @returns {qx.ui.toolbar.Button} leads visitors to the login page */
  @qx.define.Object()
  login() {
    return new qx.ui.toolbar.Button(this.tr("Log in"), "@BootstrapIcons/box-arrow-in-right/16").set({ visibility: "excluded" });
  }

  /**
   * @param {boolean} isVisitor whether nobody is logged in, so that there is no menu of a user
   * @param {boolean} offersLogin
   */
  showVisitor(isVisitor, offersLogin) {
    this.getQxObject("user").setVisibility(isVisitor ? "excluded" : "visible");
    this.getQxObject("login").setVisibility(isVisitor && offersLogin ? "visible" : "excluded");
  }

  /** Waits until the layout that has caused this is complete */
  #fitLater() {
    if (!this.#timer && !this.#isFitting) {
      this.#timer = window.setTimeout(() => {
        this.#timer = 0;
        if (!this.isDisposed() && this.getBounds()) {
          this.#fit();
        }
      }, 0);
    }
  }

  /** Shows the labels if there is enough space. The browser paints only the result */
  #fit() {
    this.#isFitting = true;
    // In a very narrow window, the toolbar is wider than the window, and labels make it even wider
    const available = Math.min(this.getBounds().width, qx.bom.Viewport.getWidth());
    this.#showLabels(true);
    qx.ui.core.queue.Manager.flush();
    const content = [this.#buttons, ...["library", "end", "admin", "user", "login"].map(id => this.getQxObject(id))];
    const visible = content.filter(widget => widget.getVisibility() !== "excluded");
    const needed = visible.reduce((sum, widget) => sum + widget.getSizeHint().width + widget.getMarginLeft() + widget.getMarginRight(), 0);
    const { left, right } = this.getInsets();
    if (needed > available - left - right) {
      this.#showLabels(false);
      qx.ui.core.queue.Manager.flush();
    }
    this.#isFitting = false;
  }

  /**
   * @param {boolean} areVisible
   */
  #showLabels(areVisible) {
    const buttons = [...this.#buttons.getChildren(), ...["library", "admin", "user", "login"].map(id => this.getQxObject(id))];
    for (const button of buttons.filter(each => each.getIcon?.())) {
      button.setShowFeatures(areVisible ? "both" : "icon");
      // The others have a tooltip that tells what a click does
      if (!(button instanceof bibliograph.SplitButton)) {
        button.setToolTipText(areVisible ? null : button.getLabel());
      }
    }
  }
}
