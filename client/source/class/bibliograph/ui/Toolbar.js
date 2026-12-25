/**
 * The toolbar at the upper edge. At the left are the buttons of plugins, at the right the name of the open library, widgets
 * of plugins, and the menus for administrators and for the user.
 *
 * Object IDs: `library`, `end`, `admin` and `user`, which own the contributions of plugins, and those of the buttons of
 * plugins.
 *
 * @asset(qx/icon/${qx.icontheme}/16/apps/preferences-security.png)
 */
@qx.decorator.Class({ name: "bibliograph.ui.Toolbar" })
class Toolbar extends qx.ui.toolbar.ToolBar {
  /** @type {qx.ui.toolbar.Part} */
  #buttons = new qx.ui.toolbar.Part();

  constructor() {
    super();
    // Has arrows at its ends if there are more buttons than fit into the window
    const buttons = new qx.ui.container.SlideBar();
    buttons.add(this.#buttons);
    this.add(buttons, { flex: 1 });
    ["library", "end", "admin", "user"].forEach(id => this.add(this.getQxObject(id)));
  }

  /** @returns {qx.ui.toolbar.Part} contains the buttons of plugins, which the toolbar owns */
  getButtons() {
    return this.#buttons;
  }

  /** @returns {qx.ui.toolbar.MenuButton} the name of the open library. Its menu has what concerns this library */
  @qx.decorator.Object()
  library() {
    return new qx.ui.toolbar.MenuButton(null, null, new qx.ui.menu.Menu()).set({ font: "bold" });
  }

  /** @returns {qx.ui.container.Composite} widgets of plugins */
  @qx.decorator.Object()
  end() {
    return new qx.ui.container.Composite(new qx.ui.layout.HBox(5).set({ alignY: "middle" })).set({ padding: [0, 5] });
  }

  /** @returns {qx.ui.toolbar.MenuButton} configuration and maintenance of the whole application */
  @qx.decorator.Object()
  admin() {
    return new qx.ui.toolbar.MenuButton(this.tr("Admin"), "icon/16/apps/preferences-security.png", new qx.ui.menu.Menu());
  }

  /** @returns {qx.ui.toolbar.MenuButton} the name of the user. Its menu has what concerns the user */
  @qx.decorator.Object()
  user() {
    return new qx.ui.toolbar.MenuButton(null, "@BootstrapIcons/person/16", new qx.ui.menu.Menu());
  }
}
