/**
 * The projects of the user, one below the other, with a toolbar for the folders of the open library.
 *
 * Object IDs: `new-library`, the button "+" beside "My libraries", which owns the entries of the point `newLibraryMenu` of the core;
 * `projects`, which owns a {@link bibliograph.plugins.folders.ProjectPanel} for each project with the ID of the
 * project; `toolbar` with `add`, `delete` and `menu`. `menu` owns the contributions of all plugins. Its menu is also the context
 * menu of the folders.
 *
 * The event `addProject` has the panel of a project that has appeared.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-add.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-remove.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/system-run.png)
 */
@qx.define.Class({
  events: { addProject: "qx.event.type.Data" },
  include: [qx.locale.MTranslation]
})
class Panel extends qx.ui.container.Composite {
  /** @type {Map<string, bibliograph.plugins.folders.ProjectPanel>} by the ID of the project */
  #projects = new Map();

  /** @type {qx.ui.container.Scroll} */
  #scroll = new qx.ui.container.Scroll();

  /** @type {qx.ui.basic.Label} */
  #hint = new qx.ui.basic.Label(this.tr("You have no libraries yet. Somebody can share one with you, or add you to a project.")).set({
    rich: true,
    textColor: "text-muted",
    padding: 8
  });

  constructor() {
    super(new qx.ui.layout.VBox());
    this.#scroll.add(this.getQxObject("projects"));
    this.add(this.#hint);
    this.add(this.#scroll, { flex: 1 });
    this.add(this.getQxObject("toolbar"));
  }

  /** @returns {qx.ui.container.Composite} */
  @qx.define.Object()
  projects() {
    return new qx.ui.container.Composite(new qx.ui.layout.VBox());
  }

  /** @returns {qx.ui.form.MenuButton} it stays when the panel "My libraries" disappears */
  @qx.define.Object("new-library")
  newLibrary() {
    const button = new qx.ui.form.MenuButton(this.tr("New library"), "@BootstrapIcons/plus-lg/16", new qx.ui.menu.Menu());
    return button.set({ appearance: "toolbar-button", showFeatures: "icon", toolTipText: button.getLabel() });
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.define.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    const add = (id, button, toolTipText) => {
      toolbar.add(button.set({ showFeatures: "icon", toolTipText }));
      toolbar.addOwnedQxObject(button, id);
    };
    const { Button, MenuButton } = qx.ui.toolbar;
    const [create, remove, more] = [this.tr("New folder"), this.tr("Delete folder"), this.tr("More actions")];
    add("add", new Button(create, "icon/16/actions/list-add.png"), create);
    add("delete", new Button(remove, "icon/16/actions/list-remove.png"), remove);
    add("menu", new MenuButton(more, "icon/16/actions/system-run.png", new qx.ui.menu.Menu()), more);
    return toolbar;
  }

  /**
   * Shows a panel for each project. Those that exist already stay as they are.
   *
   * @param {Array<{id: string, name: string, content: bibliograph.plugins.folders.Tree.Content}>} projects in the order of
   *   display
   */
  showProjects(projects) {
    const container = this.getQxObject("projects");
    this.#projects.forEach((panel, id) => {
      if (!projects.some(project => project.id === id)) {
        this.#projects.delete(id);
        if (id === bibliograph.api.OWN) {
          panel.getQxObject("header").remove(this.getQxObject("new-library"));
        }
        container.remove(panel);
        container.removeOwnedQxObject(panel);
        panel.destroy();
      }
    });
    projects.forEach(({ id, name, content }, index) => {
      const panel = this.#projects.get(id) ?? this.#createProject(id);
      if (container.indexOf(panel) !== index) {
        container.addAt(panel, index);
      }
      const hint = id === bibliograph.api.OWN ?
        this.tr("You have no libraries of your own yet. Create one with “+”.") :
        this.tr("This project has no libraries.");
      panel.showContent(name, content, hint);
    });
    this.#hint.setVisibility(projects.length ? "excluded" : "visible");
  }

  /**
   * @param {string} id
   * @returns {bibliograph.plugins.folders.ProjectPanel}
   */
  #createProject(id) {
    const panel = new bibliograph.plugins.folders.ProjectPanel();
    this.#projects.set(id, panel);
    this.getQxObject("projects").addOwnedQxObject(panel, id);
    if (id === bibliograph.api.OWN) {
      panel.getQxObject("header").addAt(this.getQxObject("new-library"), 1);
    }
    // The layout has to know the node first
    panel.getQxObject("tree").addListener("reveal", event => this.#scroll.scrollChildIntoViewY(event.getData(), null, false));
    this.fireDataEvent("addProject", { id, panel });
    return panel;
  }
}
