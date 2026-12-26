/**
 * The persons and organisations of an item, one row for each. Changes are announced when the user leaves a field.
 *
 * @typedef {{role: string, family: string, given: string|null, pids: string[]}} Creator
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.references.CreatorsField",
  events: { edited: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class CreatorsField extends qx.ui.container.Composite {
  /**
   * @type {Array<{role: qx.ui.form.SelectBox, family: qx.ui.form.TextField, given: qx.ui.form.TextField|null,
   *   pids: string[], linked: bibliograph.plugins.references.LinkedName, edit: qx.ui.form.Button|null}>}
   */
  #rows = [];

  #roles;
  #label;
  #linker;
  #list;
  #editable;

  /** Whether the program is filling in the fields */
  #filling = false;

  /**
   * @param {string[]} roles that the type of the item allows
   * @param {(role: string) => string} label translates a role
   * @param {bibliograph.plugins.references.Editor.Linker} linker links names with authority files
   * @param {boolean} [editable] otherwise, the user can only look at linked entries
   */
  constructor(roles, label, linker, editable = true) {
    super(new qx.ui.layout.VBox(4));
    this.#roles = roles;
    this.#label = label;
    this.#linker = linker;
    this.#editable = editable;
    this.#list = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    this.add(this.#list);
    // In a narrow editor, one is below the other
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.Flow(5, 4));
    buttons.add(this.getQxObject("add-person"));
    buttons.add(this.getQxObject("add-organization"));
    buttons.getChildren().forEach(button => button.setEnabled(editable));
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
      .map(({ role, family, given, pids }) => ({
        role: role.getSelection()[0]?.getModel() ?? this.#roles[0],
        family: text(family),
        given: text(given),
        pids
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
    filled.forEach((row, index) => CreatorsField.#showLinks(row, creators[index].name));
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
      this.#addRow({ role, family: "", given, pids: [], name: "" }).focus();
    });
    return button;
  }

  /**
   * @param {Creator & {name: string}} creator
   * @returns {qx.ui.form.TextField} the first field for the name
   */
  #addRow({ role, family, given, pids, name }) {
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(4));
    const roles = this.#roles.includes(role) ? this.#roles : [role, ...this.#roles];
    const select = new qx.ui.form.SelectBox().set({ width: 110 });
    roles.forEach(each => select.add(new qx.ui.form.ListItem(this.#label(each), null, each)));
    select.setModelSelection([role]);
    const familyField = new qx.ui.form.TextField(family).set({
      placeholder: given === null ? this.tr("Name") : this.tr("Family name")
    });
    const givenField = given === null ? null : new qx.ui.form.TextField(given).set({ placeholder: this.tr("Given name") });
    const remove = new qx.ui.form.Button("×").set({ toolTipText: this.tr("Remove"), padding: [0, 6] });
    const linked = new bibliograph.plugins.references.LinkedName(this.#linker.label);
    const row = { role: select, family: familyField, given: givenField, pids, linked, edit: null };
    linked.addListener("unlink", () => {
      row.pids = [];
      CreatorsField.#showLinks(row, "");
      this.#announce();
    });

    line.add(select);
    line.add(familyField, { flex: 1 });
    if (givenField) {
      line.add(givenField, { flex: 1 });
    }
    line.add(linked, { flex: 1 });
    if (this.#linker.edit) {
      row.edit = new qx.ui.form.Button("…").set({ toolTipText: this.tr("Links of this name"), padding: [0, 6] });
      row.edit.addListener("execute", () => this.#editLinks(row));
      line.add(row.edit);
    }
    line.add(remove);
    CreatorsField.#showLinks(row, name);
    // Not the whole field, so that viewers can still open a linked entry
    for (const widget of [select, familyField, givenField, remove]) {
      widget?.setEnabled(this.#editable);
    }
    row.edit?.setEnabled(this.#editable || pids.length > 0);
    linked.getQxObject("unlink").setVisibility(this.#editable && !row.edit ? "visible" : "excluded");

    this.#rows.push(row);
    this.#list.add(line);
    this.#nameRows();
    select.addListener("changeSelection", () => this.#announce());
    familyField.addListener("changeValue", () => this.#announce());
    givenField?.addListener("changeValue", () => this.#announce());
    remove.addListener("execute", () => {
      this.#release(this.#rows.indexOf(row));
      this.#rows = this.#rows.filter(other => other !== row);
      this.#nameRows();
      this.#list.remove(line);
      line.destroy();
      this.#announce();
    });
    return familyField;
  }

  /**
   * Shows the linked name in place of the fields, or the fields if there are no links
   *
   * @param {{family: qx.ui.form.TextField, given: qx.ui.form.TextField|null, pids: string[], linked: bibliograph.plugins.references.LinkedName}} row
   * @param {string} name
   */
  static #showLinks({ family, given, pids, linked }, name) {
    const printed = CreatorsField.#printed({ family, given }).filter(Boolean).join(", ");
    linked.show(pids, name || printed, printed);
    [family, given].forEach(field => field?.setVisibility(pids.length ? "excluded" : "visible"));
  }

  /**
   * @param {{family: qx.ui.form.TextField, given: qx.ui.form.TextField|null}} row
   * @returns {string[]} the parts of the printed name
   */
  static #printed({ family, given }) {
    return (given ? [family, given] : [family]).map(field => (field.getValue() ?? "").trim());
  }

  /**
   * Lets the user edit the links and the printed name
   *
   * @param {{family: qx.ui.form.TextField, given: qx.ui.form.TextField|null, pids: string[], linked: bibliograph.plugins.references.LinkedName}} row
   * @returns {Promise<void>}
   */
  async #editLinks(row) {
    const kind = row.given ? "person" : "organization";
    const result = await this.#linker.edit({ printed: CreatorsField.#printed(row), kind, pids: row.pids, editable: this.#editable });
    if (!result || !this.#rows.includes(row)) {
      return;
    }
    this.#filling = true;
    row.pids = result.pids;
    row.family.setValue(result.printed[0]);
    row.given?.setValue(result.printed[1]);
    this.#filling = false;
    CreatorsField.#showLinks(row, result.name);
    this.#announce();
  }

  /** Gives the parts of the rows object IDs with their position, such as `family-0`, `given-0`, `linked-0` and `links-0` */
  #nameRows() {
    this.#rows.forEach((_, index) => this.#release(index));
    this.#rows.forEach(({ family, given, linked, edit }, index) => {
      this.addOwnedQxObject(family, `family-${index}`);
      this.addOwnedQxObject(linked, `linked-${index}`);
      if (edit) {
        this.addOwnedQxObject(edit, `links-${index}`);
      }
      if (given) {
        this.addOwnedQxObject(given, `given-${index}`);
      }
    });
  }

  /**
   * @param {number} index
   */
  #release(index) {
    const { family, given, linked, edit } = this.#rows[index];
    for (const part of [family, given, linked, edit]) {
      if (part?.getQxOwner() === this) {
        this.removeOwnedQxObject(part);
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
