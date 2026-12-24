/**
 * The persons and organisations of an item, one row for each. Changes are announced when the user leaves a field.
 *
 * @typedef {{role: string, family: string, given: string|null, pid: string|null}} Creator
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.references.CreatorsField",
  events: { edited: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class CreatorsField extends qx.ui.container.Composite {
  /**
   * @type {Array<{role: qx.ui.form.SelectBox, family: qx.ui.form.TextField, given: qx.ui.form.TextField|null,
   *   pid: string|null, link: qx.ui.form.Button|null}>}
   */
  #rows = [];

  #roles;
  #label;
  #list;

  /** Whether the program is filling in the fields */
  #filling = false;

  /**
   * @param {string[]} roles that the type of the item allows
   * @param {(role: string) => string} label translates a role
   */
  constructor(roles, label) {
    super(new qx.ui.layout.VBox(4));
    this.#roles = roles;
    this.#label = label;
    this.#list = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    this.add(this.#list);
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    buttons.add(this.getQxObject("add-person"));
    buttons.add(this.getQxObject("add-organization"));
    this.add(buttons);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("add-person")
  addPerson() {
    return this.#addButton(this.tr("Add person"), "");
  }

  /** @returns {qx.ui.form.Button} for names that have only one part */
  @qx.decorator.Object("add-organization")
  addOrganization() {
    return this.#addButton(this.tr("Add organisation"), null);
  }

  /**
   * What the user has entered. Rows without a name are left out.
   *
   * @returns {Creator[]}
   */
  getCreators() {
    const text = field => (field ? (field.getValue() ?? "").trim() : null);
    return this.#rows
      .map(({ role, family, given, pid }) => ({
        role: role.getSelection()[0]?.getModel() ?? this.#roles[0],
        family: text(family),
        given: text(given),
        pid
      }))
      .filter(({ family, given }) => family || given);
  }

  /**
   * Shows other creators.
   *
   * @param {Array<Creator & {name: string}>} creators
   */
  setCreators(creators) {
    this.#filling = true;
    this.#list.removeAll().forEach(row => row.destroy());
    this.#rows.forEach((_, index) => this.#release(index));
    this.#rows = [];
    creators.forEach(creator => this.#addRow(creator));
    this.#filling = false;
  }

  /**
   * Shows other names for the identifiers, without touching the fields.
   *
   * @param {Array<Creator & {name: string}>} creators the same creators as `getCreators` returns
   */
  showNames(creators) {
    const filled = this.#rows.filter(({ family, given }) => family.getValue()?.trim() || given?.getValue()?.trim());
    filled.forEach(({ link }, index) => link?.setLabel(`→ ${creators[index].name}`));
  }

  /**
   * @param {string} label
   * @param {string|null} given given name of the new creator
   * @returns {qx.ui.form.Button}
   */
  #addButton(label, given) {
    const button = new qx.ui.form.Button(label);
    button.addListener("execute", () => {
      const role = this.getCreators().at(-1)?.role ?? this.#roles[0];
      this.#addRow({ role, family: "", given, pid: null, name: "" }).focus();
    });
    return button;
  }

  /**
   * @param {Creator & {name: string}} creator
   * @returns {qx.ui.form.TextField} the first field for the name
   */
  #addRow({ role, family, given, pid, name }) {
    const box = new qx.ui.container.Composite(new qx.ui.layout.VBox(2));
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(4));
    box.add(line);
    const roles = this.#roles.includes(role) ? this.#roles : [role, ...this.#roles];
    const select = new qx.ui.form.SelectBox().set({ width: 110 });
    roles.forEach(each => select.add(new qx.ui.form.ListItem(this.#label(each), null, each)));
    select.setModelSelection([role]);
    const familyField = new qx.ui.form.TextField(family).set({
      placeholder: given === null ? this.tr("Name") : this.tr("Family name")
    });
    const givenField = given === null ? null : new qx.ui.form.TextField(given).set({ placeholder: this.tr("Given name") });
    const remove = new qx.ui.form.Button("×").set({ toolTipText: this.tr("Remove"), padding: [0, 6] });
    const row = { role: select, family: familyField, given: givenField, pid, link: null };

    line.add(select);
    line.add(familyField, { flex: 1 });
    if (givenField) {
      line.add(givenField, { flex: 1 });
    }
    line.add(remove);
    if (pid) {
      const link = new qx.ui.form.Button(`→ ${name}`).set({
        toolTipText: this.tr("Linked with %1. Click to remove the link", pid),
        appearance: "label",
        cursor: "pointer",
        textColor: "link",
        alignX: "left",
        allowGrowX: false,
        marginLeft: 114
      });
      link.addListener("execute", () => {
        row.pid = null;
        link.exclude();
        this.#announce();
      });
      row.link = link;
      box.add(link);
    }

    this.#rows.push(row);
    this.#list.add(box);
    this.#nameRows();
    select.addListener("changeSelection", () => this.#announce());
    familyField.addListener("changeValue", () => this.#announce());
    givenField?.addListener("changeValue", () => this.#announce());
    remove.addListener("execute", () => {
      this.#release(this.#rows.indexOf(row));
      this.#rows = this.#rows.filter(other => other !== row);
      this.#nameRows();
      this.#list.remove(box);
      box.destroy();
      this.#announce();
    });
    return familyField;
  }

  /** Gives the fields object IDs with their position, such as `family-0` */
  #nameRows() {
    this.#rows.forEach((_, index) => this.#release(index));
    this.#rows.forEach(({ family, given }, index) => {
      this.addOwnedQxObject(family, `family-${index}`);
      if (given) {
        this.addOwnedQxObject(given, `given-${index}`);
      }
    });
  }

  /**
   * @param {number} index
   */
  #release(index) {
    for (const field of [this.#rows[index].family, this.#rows[index].given]) {
      if (field?.getQxOwner() === this) {
        this.removeOwnedQxObject(field);
      }
    }
  }

  /** Tells that the user has changed something */
  #announce() {
    if (!this.#filling) {
      this.fireEvent("edited");
    }
  }
}
