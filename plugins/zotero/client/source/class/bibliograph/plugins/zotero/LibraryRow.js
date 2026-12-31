/**
 * A library in Zotero that the user can tick in {@link bibliograph.plugins.zotero.ConnectWindow}, and give another name.
 *
 * Object IDs: `selected`, `rename` and `name`.
 *
 * @typedef {{address: string, name: string, type: "user"|"private"|"public", items: number|null, can_edit: boolean}} Choice
 */
@qx.define.Class({ events: { change: "qx.event.type.Event" } })
class LibraryRow extends qx.ui.container.Composite {
  /** @type {Choice} */
  #choice;

  /** @type {string} */
  #suggested;

  /**
   * @param {Choice} choice
   */
  constructor(choice) {
    super(new qx.ui.layout.VBox(4));
    this.#choice = choice;
    this.#suggested = String(choice.type === "user" ? this.tr("Library of %1", choice.name) : choice.name);
    this.set({ decorator: "border-top", padding: [6, 8, 6, 8] });
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(8));
    const types = { user: this.tr("Personal library"), private: this.tr("Private group"), public: this.tr("Public group") };
    const { escape } = qx.bom.String;
    const label = new qx.ui.basic.Label(
      `${escape(this.#suggested)}<br><small style="opacity: 0.7">${escape(String(types[choice.type]))}</small>`
    ).set({ rich: true, allowGrowX: true, alignY: "middle" });
    label.addListener("tap", () => this.getQxObject("selected").toggleValue());
    const language = qx.locale.Manager.getInstance().getLanguage();
    const items = new qx.ui.basic.Label(choice.items === null ? "–" : choice.items.toLocaleString(language));
    const allows = new qx.ui.basic.Label(choice.can_edit ? this.tr("Read and change") : this.tr("Read only"));
    line.add(this.getQxObject("selected"));
    line.add(label, { flex: 1 });
    line.add(items.set({ width: 60, textAlign: "right", alignY: "middle" }));
    line.add(allows.set({ width: 120, alignY: "middle" }));
    line.add(this.getQxObject("rename"));
    this.add(line);
    this.add(this.getQxObject("name"));
  }

  /** @returns {qx.ui.form.CheckBox} */
  @qx.define.Object()
  selected() {
    const box = new qx.ui.form.CheckBox().set({ alignY: "middle" });
    box.getContentElement().setAttribute("aria-label", this.#suggested);
    box.addListener("changeValue", event => {
      const isSelected = event.getData();
      this.setBackgroundColor(isSelected ? "background-selected" : null);
      this.setTextColor(isSelected ? "text-selected" : null);
      this.getQxObject("rename").setVisibility(isSelected ? "visible" : "hidden");
      if (!isSelected) {
        this.getQxObject("name").exclude();
      }
      this.fireEvent("change");
    });
    return box;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  rename() {
    const button = new qx.ui.form.Button(null, "@BootstrapIcons/pencil/14").set({
      toolTipText: this.tr("Give it another name here"),
      visibility: "hidden",
      alignY: "middle"
    });
    button.getContentElement().setAttribute("aria-label", String(button.getToolTipText()));
    button.addListener("execute", () => {
      this.getQxObject("name").show();
      this.getQxObject("name").focus();
    });
    return button;
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.define.Object()
  name() {
    const field = new qx.ui.form.TextField(this.#suggested).set({ visibility: "excluded", marginLeft: 26 });
    field.getContentElement().setAttribute("aria-label", this.tr("Name").toString());
    return field;
  }

  /** @returns {string} for example `groups/7` */
  getAddress() {
    return this.#choice.address;
  }

  /** @returns {string} the name that the library gets */
  getLibraryName() {
    return (this.getQxObject("name").getValue() ?? "").trim() || this.#suggested;
  }

  /** @returns {boolean} */
  isSelected() {
    return this.getQxObject("selected").getValue();
  }

  /**
   * @param {boolean} isSelected
   */
  select(isSelected) {
    this.getQxObject("selected").setValue(isSelected);
  }

  /**
   * Shows the row only if its name contains a text
   *
   * @param {string} text in small letters
   */
  filter(text) {
    this.setVisibility(this.#suggested.toLowerCase().includes(text) ? "visible" : "excluded");
  }
}
