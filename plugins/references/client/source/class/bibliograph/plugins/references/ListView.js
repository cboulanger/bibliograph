/**
 * The table of items, with a line above it that tells what it shows, and a toolbar below it.
 *
 * Object IDs: `table`; `location` with `library`; `toolbar` with `add`, `delete`, `menu`, `reload` and `status`, which has
 * `number` and `problem`. `location`, `menu` and `status` also own the contributions of other plugins.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-add.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-remove.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/system-run.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/view-refresh.png)
 */
@qx.decorator.Class({ name: "bibliograph.plugins.references.ListView", include: [qx.locale.MTranslation] })
class ListView extends qx.ui.container.Composite {
  /** @type {Map<string, qx.ui.container.Composite>} what contains the labels of other plugins, by the ID of the line */
  #labels = new Map();

  /**
   * @param {bibliograph.plugins.references.Table} table
   */
  constructor(table) {
    super(new qx.ui.layout.VBox());
    this.setMinHeight(100);
    const header = new qx.ui.toolbar.ToolBar();
    header.add(this.getQxObject("location"), { flex: 1 });
    this.add(header);
    this.add(table, { flex: 1 });
    this.addOwnedQxObject(table, "table");
    this.add(this.getQxObject("toolbar"));
  }

  /**
   * @param {"location"|"status"} id
   * @returns {qx.ui.container.Composite} contains the labels of other plugins, which the line owns
   */
  getLabels(id) {
    return this.#labels.get(id);
  }

  /** @returns {qx.ui.container.Composite} */
  @qx.decorator.Object()
  location() {
    return this.#createLine("location", "library");
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.decorator.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    const add = (id, button, toolTipText, options) => {
      toolbar.add(button.set({ showFeatures: "icon", toolTipText }), options);
      toolbar.addOwnedQxObject(button, id);
    };
    const { Button, MenuButton } = qx.ui.toolbar;
    const [create, remove, more, reload] = [this.tr("New"), this.tr("Delete"), this.tr("More actions"), this.tr("Reload")];
    add("add", new MenuButton(create, "icon/16/actions/list-add.png").set({ enabled: false }), create);
    add("delete", new Button(remove, "icon/16/actions/list-remove.png"), remove);
    add("menu", new MenuButton(more, "icon/16/actions/system-run.png", new qx.ui.menu.Menu()), more);
    add("reload", new Button(reload, "icon/16/actions/view-refresh.png"), reload);
    const status = this.#createLine("status", "number", "problem");
    status.getQxObject("problem").setTextColor("invalid");
    toolbar.add(status, { flex: 1 });
    toolbar.addOwnedQxObject(status, "status");
    return toolbar;
  }

  /**
   * Creates a line of labels, which those of other plugins follow
   *
   * @param {string} id
   * @param {...string} labels their object IDs
   * @returns {qx.ui.container.Composite}
   */
  #createLine(id, ...labels) {
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(4).set({ alignY: "middle" })).set({ padding: 5 });
    for (const each of labels) {
      const label = new qx.ui.basic.Label();
      line.add(label);
      line.addOwnedQxObject(label, each);
    }
    const others = new qx.ui.container.Composite(new qx.ui.layout.HBox(4)).set({ allowGrowY: false });
    line.add(others);
    this.#labels.set(id, others);
    return line;
  }
}
