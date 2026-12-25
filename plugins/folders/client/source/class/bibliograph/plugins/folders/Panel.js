/**
 * The tree of folders with a line above it and a toolbar below it.
 *
 * Object IDs: `tree`; `toolbar` with `add`, `delete`, `menu` and `reload`. `menu` owns the contributions of all plugins.
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-add.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/list-remove.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/system-run.png)
 * @asset(qx/icon/${qx.icontheme}/16/actions/view-refresh.png)
 */
@qx.decorator.Class({ name: "bibliograph.plugins.folders.Panel", include: [qx.locale.MTranslation] })
class Panel extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.VBox());
    const header = new qx.ui.toolbar.ToolBar();
    header.add(new qx.ui.basic.Label(this.tr("Folders")).set({ padding: 5, allowGrowX: true }), { flex: 1 });
    header.add(new qx.ui.basic.Label("#").set({ padding: [5, 8], toolTipText: this.tr("Number of items") }));
    this.add(header);
    this.add(this.getQxObject("tree"), { flex: 1 });
    this.add(this.getQxObject("toolbar"));
  }

  /** @returns {bibliograph.plugins.folders.Tree} */
  @qx.decorator.Object()
  tree() {
    return new bibliograph.plugins.folders.Tree();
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
}
