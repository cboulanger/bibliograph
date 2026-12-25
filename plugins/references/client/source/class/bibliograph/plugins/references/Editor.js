/**
 * The form for one item, built from the schema of the library. Changes are saved when the user leaves a field.
 *
 * Object IDs:
 *
 * - `title`: persons, year and title of the item, above the form
 * - `message`: what is selected, and whether saving was successful
 * - `main`: the page with the fields `type`, `creators` and `field-<name>`. `link-field-<name>` is below a field with a linked
 *   name, and `choose-field-<name>` is the button to link one
 * - `about`: the page with long texts, also `field-<name>`, `tags`, and `notes`, see {@link bibliograph.plugins.references.Notes}
 * - `toolbar`: below the form, with `reload`, and `main` and `about`, which show the pages
 *
 * @asset(qx/icon/${qx.icontheme}/16/actions/view-refresh.png)
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.references.Editor",
  events: { edited: "qx.event.type.Data", convert: "qx.event.type.Data", reload: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class Editor extends qx.ui.container.Composite {
  /**
   * The parts of the item that the form shows: how to read and fill the widget, the value that the user has started from,
   * and how many changes are being saved
   *
   * @type {Map<string, {get: () => unknown, set: (item: object, isOther: boolean) => void, shown: unknown, saving: number,
   *   widget: qx.ui.core.Widget}>}
   */
  #parts = new Map();

  /** @type {{key: string, type: string}|null} */
  #item = null;

  /** @type {string} what the present form was built for */
  #built = "";

  /** @type {qx.ui.container.Composite} the fields of the page `main` */
  #form;

  /** @type {qx.ui.container.Composite} the long texts of the page `about` */
  #texts;

  /** @type {qx.ui.container.Composite} the tags on the page `about` */
  #tags;

  /** @type {bibliograph.plugins.references.Notes} */
  #notes;

  /** @type {qx.ui.container.Stack} */
  #pages = new qx.ui.container.Stack();

  /** @type {qx.ui.core.Widget[]} the widgets of the form that have an object ID */
  #fields = [];

  /** @type {bibliograph.plugins.references.Editor.Choose|null} */
  #choose = null;

  /** Whether the program is filling in the fields */
  #filling = false;

  /**
   * @param {bibliograph.plugins.references.Notes} notes shown on the page `about`
   */
  constructor(notes) {
    super(new qx.ui.layout.VBox());
    this.set({ minWidth: 300, minHeight: 100 });
    this.#notes = notes;
    const header = new qx.ui.toolbar.ToolBar();
    header.add(this.getQxObject("title"), { flex: 1 });
    this.add(header);
    this.add(this.getQxObject("message"));
    this.#pages.add(this.getQxObject("main"));
    this.#pages.add(this.getQxObject("about"));
    this.add(this.#pages, { flex: 1 });
    this.add(this.getQxObject("toolbar"));
    this.clear();
  }

  /** @returns {qx.ui.basic.Label} persons, year and title of the item */
  @qx.decorator.Object()
  title() {
    return new qx.ui.basic.Label().set({ font: "bold", padding: 5, allowGrowX: true });
  }

  /** @returns {qx.ui.container.Scroll} */
  @qx.decorator.Object()
  main() {
    // Pairs of a label and a field, two in each row
    const layout = new qx.ui.layout.Grid(8, 6);
    [0, 2].forEach(column => layout.setColumnMaxWidth(column, 140));
    [1, 3].forEach(column => layout.setColumnFlex(column, 1));
    this.#form = new qx.ui.container.Composite(layout).set({ padding: 10 });
    return new qx.ui.container.Scroll(this.#form);
  }

  /** @returns {qx.ui.container.Scroll} */
  @qx.decorator.Object()
  about() {
    this.#texts = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    this.#tags = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    const columns = new qx.ui.container.Composite(new qx.ui.layout.HBox(10)).set({ padding: 10 });
    // Texts and notes get more space than tags
    [[this.#texts, 2], [this.#tags, 1], [this.#notes, 2]].forEach(([column, flex]) => {
      column.setWidth(100 * flex);
      columns.add(column, { flex });
    });
    const page = new qx.ui.container.Scroll(columns);
    page.addOwnedQxObject(this.#notes, "notes");
    return page;
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.decorator.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    const reload = new qx.ui.toolbar.Button(this.tr("Reload"), "icon/16/actions/view-refresh.png");
    reload.set({ showFeatures: "icon", toolTipText: this.tr("Reload") });
    reload.addListener("execute", () => this.fireEvent("reload"));
    toolbar.add(reload);
    toolbar.addOwnedQxObject(reload, "reload");
    toolbar.add(new qx.ui.toolbar.Separator());
    const group = new qx.ui.form.RadioGroup();
    for (const [id, label] of [["main", this.tr("Main")], ["about", this.tr("About")]]) {
      const button = new qx.ui.toolbar.RadioButton(label);
      button.setModel(id);
      group.add(button);
      toolbar.add(button);
      toolbar.addOwnedQxObject(button, id);
    }
    group.addListener("changeSelection", event => this.#pages.setSelection([this.getQxObject(event.getData()[0].getModel())]));
    return toolbar;
  }

  /** @returns {qx.ui.basic.Label} what is selected, and whether saving was successful */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, padding: 10, visibility: "excluded" });
  }

  /**
   * Shows a message above the form.
   *
   * @param {string} text plain text, empty to remove the message
   * @param {boolean} [isError]
   */
  showMessage(text, isError = false) {
    this.getQxObject("message").set({
      value: qx.bom.String.escape(String(text)),
      visibility: text ? "visible" : "excluded",
      textColor: isError ? "invalid" : null
    });
  }

  /**
   * Sets how users find the entry that a name stands for. The form is built again when the next item is shown.
   *
   * @typedef {(options: {text: string, kind: string, pid: string|null}) => Promise<{pid: string, name: string}|null>} Choose
   * @param {Choose|null} choose null removes the buttons
   */
  setChooser(choose) {
    this.#choose = choose;
    this.#built = "";
    this.#item = null;
  }

  /** Removes the form */
  clear() {
    this.#item = null;
    this.getQxObject("title").setValue("");
    this.#notes.clear();
    this.#pages.exclude();
    this.getQxObject("toolbar").exclude();
  }

  /**
   * Shows an item. If it is the present one, fields that the user is just changing stay as they are.
   *
   * @param {bibliograph.plugins.references.Draft.Item} item
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {boolean} editable
   */
  show(item, schema, editable) {
    const other = this.#item?.key !== item.key;
    const form = JSON.stringify([item.type, editable, Object.keys(item.fields).filter(name => !schema.types[item.type]?.fields.includes(name))]);
    if (form !== this.#built) {
      this.#build(item, schema, editable);
      this.#built = form;
    }
    this.#item = item;
    this.#filling = true;
    const { Draft } = bibliograph.plugins.references;
    for (const [part, entry] of this.#parts) {
      if (other) {
        entry.saving = 0;
      }
      if (other || (!entry.saving && Draft.equal(entry.get(), entry.shown))) {
        entry.set(item, other);
        entry.shown = Draft.part(item, part);
        entry.widget.setValid?.(true);
      }
    }
    this.#filling = false;
    this.#showLinks(item);
    this.getQxObject("title").setValue(bibliograph.plugins.references.Schema.describe(schema, item));
    this.#pages.show();
    this.getQxObject("toolbar").show();
    if (other) {
      // They are loaded separately
      this.#notes.clear();
      this.#pages.getChildren().forEach(page => page.scrollToY(0));
    }
  }

  /**
   * Ends the saving of parts that the event `edited` has announced. Call `show` afterwards.
   *
   * @param {string[]} parts
   */
  settle(parts) {
    for (const part of parts) {
      const entry = this.#parts.get(part);
      if (entry) {
        entry.saving = Math.max(0, entry.saving - 1);
      }
    }
  }

  /**
   * Marks parts as not saved. The text stays, so that the user can correct it.
   *
   * @param {string[]} parts
   * @param {bibliograph.plugins.references.Draft.Item} item what is saved
   */
  markUnsaved(parts, item) {
    for (const part of parts) {
      const entry = this.#parts.get(part);
      if (entry) {
        entry.shown = bibliograph.plugins.references.Draft.part(item, part);
        entry.widget.setValid?.(false);
      }
    }
  }

  /**
   * Shows the type that the item has, if the user has chosen another one that was not saved.
   *
   * @param {bibliograph.plugins.references.Draft.Item} item
   */
  showType(item) {
    this.#filling = true;
    this.#parts.get("type")?.set(item);
    this.#filling = false;
  }

  /**
   * @param {object} item
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {boolean} editable
   */
  #build(item, schema, editable) {
    const { Schema, CreatorsField } = bibliograph.plugins.references;
    this.#fields.forEach(widget => widget.getQxOwner().removeOwnedQxObject(widget));
    this.#fields = [];
    [this.#form, this.#texts, this.#tags].forEach(part => part.removeAll().forEach(widget => widget.destroy()));
    this.#parts.clear();
    const info = schema.types[item.type] ?? { fields: [], creators: [] };
    // Fields that the schema does not know, from another system
    const names = [...info.fields, ...Object.keys(item.fields).filter(name => !info.fields.includes(name))];
    const [main, about] = [this.getQxObject("main"), this.getQxObject("about")];
    let row = 0;
    let column = 0;
    const add = (label, widget, id, { isWide = false, link, choose } = {}) => {
      if (isWide && column) {
        row++;
        column = 0;
      }
      const text = new qx.ui.basic.Label(label).set({ rich: true, textAlign: "right", paddingTop: 4, buddy: widget });
      this.#form.add(text, { row, column });
      const cell = new qx.ui.container.Composite(new qx.ui.layout.VBox(2));
      if (choose) {
        const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(4));
        line.add(widget, { flex: 1 });
        line.add(choose);
        cell.add(line);
        this.#own(main, choose, `choose-${id}`, editable);
      } else {
        cell.add(widget);
      }
      this.#own(main, widget, id, editable);
      if (link) {
        cell.add(link);
        this.#own(main, link, `link-${id}`, editable);
      }
      this.#form.add(cell, { row, column: column + 1, colSpan: isWide ? 3 : 1 });
      if (isWide || column) {
        row++;
        column = 0;
      } else {
        column = 2;
      }
    };
    const addText = (part, label, widget, id) => {
      part.add(new qx.ui.basic.Label(label).set({ buddy: widget }));
      part.add(widget.set({ minHeight: 60 }), { flex: 1 });
      this.#own(about, widget, id, editable);
    };

    const type = new qx.ui.form.SelectBox();
    const types = Schema.types(schema);
    if (!schema.types[item.type]) {
      types.unshift({ type: item.type, label: item.type });
    }
    types.forEach(entry => type.add(new qx.ui.form.ListItem(entry.label, null, entry.type)));
    type.setModelSelection([item.type]);
    type.addListener("changeSelection", () => {
      const chosen = type.getSelection()[0]?.getModel();
      if (!this.#filling && chosen && chosen !== this.#item.type) {
        this.fireDataEvent("convert", chosen);
      }
    });
    add(this.tr("Type"), type, "type");
    this.#parts.set("type", {
      widget: type,
      shown: item.type,
      saving: 0,
      // The type changes only together with the fields, see the event `convert`
      get: () => this.#parts.get("type").shown,
      set: ({ type: name }) => type.setModelSelection([name])
    });

    names.forEach((name, index) => {
      this.#addField(name, schema, add, (...field) => addText(this.#texts, ...field));
      if (index === 0 && info.creators.length) {
        const creators = new CreatorsField(info.creators, role => Schema.label(schema, "creators", role), this.#choose);
        creators.addListener("edited", () => this.#edited("creators"));
        add(this.tr("Persons"), creators, "creators", { isWide: true });
        this.#parts.set("creators", {
          widget: creators,
          shown: null,
          saving: 0,
          get: () => creators.getCreators(),
          set: ({ creators: value }, isOther) => {
            const { Draft } = bibliograph.plugins.references;
            // Rebuilding the rows would take away the focus
            if (isOther || !Draft.equal(creators.getCreators(), Draft.part({ creators: value }, "creators"))) {
              creators.setCreators(value);
            } else {
              creators.showNames(value);
            }
          }
        });
      }
    });

    this.#texts.setVisibility(this.#texts.hasChildren() ? "visible" : "excluded");
    const tags = new qx.ui.form.TextArea().set({ placeholder: this.tr("One per line") });
    tags.addListener("changeValue", () => this.#edited("tags"));
    addText(this.#tags, this.tr("Tags"), tags, "tags");
    this.#parts.set("tags", {
      widget: tags,
      shown: null,
      saving: 0,
      get: () => [...new Set((tags.getValue() ?? "").split("\n").map(tag => tag.trim()).filter(Boolean))],
      set: ({ tags: value }) => tags.setValue(value.join("\n"))
    });
  }

  /**
   * @param {string} name
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {(label: string, widget: qx.ui.core.Widget, id: string, options: {isWide: boolean, link?: qx.ui.core.Widget,
   *   choose?: qx.ui.core.Widget}) => void} add
   * @param {(label: string, widget: qx.ui.core.Widget, id: string) => void} addText
   */
  #addField(name, schema, add, addText) {
    const { Schema } = bibliograph.plugins.references;
    const long = schema.fields[name]?.kind === "long";
    const field = long ? new qx.ui.form.TextArea() : new qx.ui.form.TextField();
    const part = `field:${name}`;
    field.addListener("changeValue", () => this.#edited(part));
    let link;
    let choose;
    const kind = schema.fields[name]?.names;
    if (kind && this.#choose) {
      choose = new qx.ui.form.Button("…").set({ toolTipText: this.tr("Link this name"), padding: [0, 6] });
      choose.addListener("execute", () => this.#link(name, kind, field, link));
    }
    if (kind) {
      link = new qx.ui.form.Button().set({ appearance: "label", textColor: "link", alignX: "left", allowGrowX: false, visibility: "excluded" });
      link.addListener("execute", () => this.fireDataEvent("edited", { [`pid:${name}`]: { from: link.getUserData("pid"), to: null } }));
    }
    const label = Schema.label(schema, "fields", name);
    if (long) {
      addText(label, field, `field-${name}`);
    } else {
      add(label, field, `field-${name}`, { isWide: Schema.isWide(schema, name), link, choose });
    }
    this.#parts.set(part, {
      widget: field,
      shown: "",
      saving: 0,
      get: () => (field.getValue() ?? "").trim(),
      set: ({ fields }) => field.setValue(fields[name] ?? "")
    });
  }

  /**
   * Lets the user choose the entry that the content of a field stands for
   *
   * @param {string} name of the field
   * @param {string} kind
   * @param {qx.ui.form.AbstractField} field
   * @param {qx.ui.form.Button} link shows the present link
   * @returns {Promise<void>}
   */
  async #link(name, kind, field, link) {
    const { key } = this.#item;
    const from = link.getUserData("pid");
    const found = await this.#choose({ text: (field.getValue() ?? "").trim(), kind, pid: from });
    if (!found || this.#item?.key !== key || field.isDisposed()) {
      return;
    }
    if (!field.getValue()?.trim()) {
      field.setValue(found.name);
    }
    if (found.pid !== from) {
      this.fireDataEvent("edited", { [`pid:${name}`]: { from, to: found.pid } });
    }
  }

  /**
   * Gives a widget of the form an object ID
   *
   * @param {qx.ui.core.Widget} page
   * @param {qx.ui.core.Widget} widget
   * @param {string} id
   * @param {boolean} editable
   */
  #own(page, widget, id, editable) {
    page.addOwnedQxObject(widget, id);
    this.#fields.push(widget);
    widget.setEnabled(editable);
  }

  /**
   * Shows the names that belong to identifiers
   *
   * @param {{pids: Record<string, string>, names: Record<string, string>}} item
   */
  #showLinks(item) {
    const page = this.getQxObject("main");
    for (const part of this.#parts.keys()) {
      const [kind, name] = part.split(":");
      const id = `link-field-${name}`;
      if (kind === "field" && page.hasOwnedQxObject(id)) {
        const link = page.getQxObject(id);
        const pid = item.pids[name];
        link.setUserData("pid", pid ?? null);
        link.set({
          label: pid ? `→ ${item.names[name]}` : "",
          toolTipText: pid ? this.tr("Linked with %1. Click to remove the link", pid) : null,
          cursor: "pointer",
          visibility: pid ? "visible" : "excluded"
        });
      }
    }
  }

  /**
   * Announces a change by the user
   *
   * @param {string} part
   */
  #edited(part) {
    const entry = this.#parts.get(part);
    const value = entry?.get();
    if (this.#filling || !entry || bibliograph.plugins.references.Draft.equal(value, entry.shown)) {
      return;
    }
    const from = entry.shown;
    entry.shown = value;
    entry.saving++;
    entry.widget.setValid?.(true);
    this.fireDataEvent("edited", { [part]: { from, to: value } });
  }
}
