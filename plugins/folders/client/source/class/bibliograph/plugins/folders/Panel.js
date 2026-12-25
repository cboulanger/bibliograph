/**
 * The projects of the user, one below the other, with a toolbar for the folders of the open library.
 *
 * Object IDs: `projects`, which owns a {@link bibliograph.plugins.folders.ProjectPanel} for each project with the ID of the
 * project; `toolbar` with `add`, `delete`, `menu` and `reload`. `menu` owns the contributions of all plugins.
 *
 * The event `addProject` has the panel of a project that has appeared.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-add.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-remove.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/system-run.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/view-refresh.png)
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.folders.Panel",
  events: { addProject: "qx.event.type.Data" },
  include: [qx.locale.MTranslation]
})
class Panel extends qx.ui.container.Composite {
  /** @type {Map<string, bibliograph.plugins.folders.ProjectPanel>} by the ID of the project */
  #projects = new Map();

  /** @type {qx.ui.container.Scroll} */
  #scroll = new qx.ui.container.Scroll();

  /** @type {qx.ui.basic.Label} */
  #hint = new qx.ui.basic.Label(this.tr("You are not a member of any project yet.")).set({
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
  @qx.decorator.Object()
  projects() {
    return new qx.ui.container.Composite(new qx.ui.layout.VBox());
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.decorator.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    const add = (id, button, toolTipText) => {
      toolbar.add(button.set({ showFeatures: "icon", toolTipText }));
      toolbar.addOwnedQxObject(button, id);
    };
    const { Button, MenuButton } = qx.ui.toolbar;
    const [create, remove, more, reload] =
      [this.tr("New folder"), this.tr("Delete folder"), this.tr("More actions"), this.tr("Reload")];
    add("add", new Button(create, "icon/16/actions/list-add.png"), create);
    add("delete", new Button(remove, "icon/16/actions/list-remove.png"), remove);
    add("menu", new MenuButton(more, "icon/16/actions/system-run.png", new qx.ui.menu.Menu()), more);
    add("reload", new Button(reload, "icon/16/actions/view-refresh.png"), reload);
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
      panel.showContent(name, content);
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
    // The layout has to know the node first
    panel.getQxObject("tree").addListener("reveal", event => this.#scroll.scrollChildIntoViewY(event.getData(), null, false));
    this.fireDataEvent("addProject", { id, panel });
    return panel;
  }
}
