/**
 * The page with a list of services that administrators add themselves, such as servers of the institution. Object IDs: `list`,
 * `remove`, and `form` with the fields of a new one, see {@link bibliograph.plugins.access_admin.SettingsForm}.
 *
 * @typedef {{id: string, label: string, fields: Array<Record<string, unknown>>,
 *   entries: Array<{id: string, label: string, address: string}>}} ServiceList
 */
@qx.decorator.Class()
class Services extends qx.ui.tabview.Page {
  #options;

  /** @type {qx.ui.container.Composite} */
  #place;

  /**
   * @param {ServiceList} services
   * @param {object} options the functions show errors themselves
   * @param {(values: Record<string, unknown>) => Promise<void>} options.add
   * @param {(id: string, label: string) => Promise<void>} options.remove
   */
  constructor(services, options) {
    super(services.label);
    this.#options = options;
    this.setLayout(new qx.ui.layout.HBox(15));
    const left = new qx.ui.container.Composite(new qx.ui.layout.VBox(5));
    left.add(this.getQxObject("list"), { flex: 1 });
    left.add(this.getQxObject("remove"));
    this.add(left);
    this.#place = new qx.ui.container.Composite(new qx.ui.layout.VBox(8));
    this.add(new qx.ui.container.Scroll(this.#place), { flex: 1 });
    this.showServices(services);
  }

  /** @returns {qx.ui.form.List} */
  @qx.decorator.Object()
  list() {
    const list = new qx.ui.form.List().set({ width: 250 });
    list.addListener("changeSelection", () => this.getQxObject("remove").setEnabled(!list.isSelectionEmpty()));
    return list;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("remove")
  removeButton() {
    const button = new qx.ui.form.Button(this.tr("Remove")).set({ enabled: false });
    button.addListener("execute", () => {
      const { id, label } = this.getQxObject("list").getSelection()[0].getModel();
      this.#options.remove(id, label);
    });
    return button;
  }

  /**
   * Shows the present services, and an empty form for a new one
   *
   * @param {ServiceList} services
   */
  showServices({ fields, entries }) {
    const list = this.getQxObject("list");
    list.removeAll().forEach(item => item.destroy());
    entries.forEach(entry => list.add(new qx.ui.form.ListItem(`${entry.label}, ${entry.address}`, null, entry)));
    list.resetSelection();
    const old = this.getQxObject("form");
    if (old) {
      this.removeOwnedQxObject(old);
    }
    this.#place.removeAll().forEach(widget => widget.destroy());
    this.#place.add(new qx.ui.basic.Label(this.tr("Add a service")).set({ font: "bold" }));
    const values = Object.fromEntries(fields.map(({ id, default: value }) => [id, value]));
    const form = new bibliograph.plugins.access_admin.SettingsForm({ fields, values, can_check: false });
    const add = form.getQxObject("save");
    add.setLabel(this.tr("Add"));
    add.addListener("execute", async () => {
      add.setEnabled(false);
      await this.#options.add(form.getChanges());
      if (!add.isDisposed()) {
        add.setEnabled(true);
      }
    });
    this.addOwnedQxObject(form, "form");
    this.#place.add(form);
  }
}
