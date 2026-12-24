/**
 * The toolbar at the upper edge, with the user, the buttons of plugins, the name of the open library, and widgets of plugins
 * at the right end.
 *
 * Object IDs: `logout`, `user-name`, `setup`, `library-name` and `end`, and those of the buttons of plugins.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/application-exit.png)
 * @asset(qx/icon/${qx.icontheme}/16/apps/preferences-users.png)
 * @asset(qx/icon/${qx.icontheme}/16/categories/system.png)
 */
@qx.decorator.Class({ name: "bibliograph.ui.Toolbar", events: { logout: "qx.event.type.Event" } })
class Toolbar extends qx.ui.toolbar.ToolBar {
  /** @type {qx.ui.toolbar.Part} */
  #buttons = new qx.ui.toolbar.Part();

  constructor() {
    super();
    this.add(this.getQxObject("logout"));
    this.add(this.getQxObject("user-name"));
    this.add(new qx.ui.toolbar.Separator());
    // Has arrows at its ends if there are more buttons than fit into the window
    const buttons = new qx.ui.container.SlideBar();
    buttons.add(this.#buttons);
    buttons.add(this.getQxObject("setup"));
    this.add(buttons, { flex: 1 });
    this.add(this.getQxObject("library-name"));
    this.add(this.getQxObject("end"));
  }

  /** @returns {qx.ui.toolbar.Part} contains the buttons of plugins, which the toolbar owns */
  getButtons() {
    return this.#buttons;
  }

  /** @returns {qx.ui.toolbar.Button} */
  @qx.decorator.Object()
  logout() {
    const button = new qx.ui.toolbar.Button(this.tr("Log out"), "icon/16/actions/application-exit.png");
    button.addListener("execute", () => this.fireEvent("logout"));
    return button;
  }

  /** @returns {qx.ui.basic.Atom} name of the user */
  @qx.decorator.Object("user-name")
  userName() {
    return new qx.ui.basic.Atom(null, "icon/16/apps/preferences-users.png").set({ alignY: "middle", padding: [0, 8] });
  }

  /** @returns {qx.ui.toolbar.MenuButton} menu of plugins for settings and administration */
  @qx.decorator.Object()
  setup() {
    const button = new qx.ui.toolbar.MenuButton(this.tr("Setup"), "icon/16/categories/system.png", new qx.ui.menu.Menu());
    return button.set({ showArrow: true });
  }

  /** @returns {qx.ui.basic.Label} name of the open library */
  @qx.decorator.Object("library-name")
  libraryName() {
    return new qx.ui.basic.Label().set({ alignY: "middle", padding: [0, 10], font: "bold" });
  }

  /** @returns {qx.ui.container.Composite} widgets of plugins at the right end */
  @qx.decorator.Object()
  end() {
    return new qx.ui.container.Composite(new qx.ui.layout.HBox(5).set({ alignY: "middle" })).set({ padding: [0, 5] });
  }
}
