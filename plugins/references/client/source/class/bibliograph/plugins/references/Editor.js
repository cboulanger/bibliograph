/**
 * The form for one item, built from the schema of the library. Changes are saved when the user leaves a field.
 *
 * Object IDs of the fields are `type`, `creators`, `tags` and `field-<name>`, and `link-field-<name>` below a field with
 * a linked name. The buttons to link names are `choose-field-<name>`. For `notes`, see
 * {@link bibliograph.plugins.references.Notes}.
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.references.Editor",
  events: { edited: "qx.event.type.Data", convert: "qx.event.type.Data" },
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

  #form;
  #scroll;

  /** @type {qx.ui.core.Widget[]} the widgets of the form that have an object ID */
  #fields = [];

  /** @type {bibliograph.plugins.references.Editor.Choose|null} */
  #choose = null;

  /** Whether the program is filling in the fields */
  #filling = false;

  /**
   * @param {bibliograph.plugins.references.Notes} notes shown below the form
   */
  constructor(notes) {
    super(new qx.ui.layout.VBox());
    this.set({ minWidth: 300 });
    this.#form = new qx.ui.container.Composite(new qx.ui.layout.Grid(8, 6)).set({ padding: 10 });
    this.#form.getLayout().setColumnFlex(1, 1);
    this.#form.getLayout().setColumnMaxWidth(0, 140);
    const content = new qx.ui.container.Composite(new qx.ui.layout.VBox());
    content.add(this.#form);
    content.add(notes);
    this.addOwnedQxObject(notes, "notes");
    this.#scroll = new qx.ui.container.Scroll(content);
    this.add(this.getQxObject("message"));
    this.add(this.#scroll, { flex: 1 });
    this.#scroll.exclude();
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
    this.getQxObject("notes").clear();
    this.#scroll.exclude();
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
    this.#scroll.show();
    if (other) {
      // They are loaded separately
      this.getQxObject("notes").clear();
      this.#scroll.scrollToY(0);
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
    this.#fields.forEach(widget => this.removeOwnedQxObject(widget));
    this.#fields = [];
    this.#form.removeAll().forEach(widget => widget.destroy());
    this.#parts.clear();
    const info = schema.types[item.type] ?? { fields: [], creators: [] };
    // Fields that the schema does not know, from another system
    const names = [...info.fields, ...Object.keys(item.fields).filter(name => !info.fields.includes(name))];
    let row = 0;
    const add = (label, widget, id, link, choose) => {
      const text = new qx.ui.basic.Label(label).set({ rich: true, textAlign: "right", paddingTop: 4, buddy: widget });
      this.#form.add(text, { row, column: 0 });
      const cell = new qx.ui.container.Composite(new qx.ui.layout.VBox(2));
      if (choose) {
        const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(4));
        line.add(widget, { flex: 1 });
        line.add(choose);
        cell.add(line);
        this.#own(choose, `choose-${id}`, editable);
      } else {
        cell.add(widget);
      }
      this.#own(widget, id, editable);
      if (link) {
        cell.add(link);
        this.#own(link, `link-${id}`, editable);
      }
      this.#form.add(cell, { row, column: 1 });
      row++;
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
      this.#addField(name, schema, add);
      if (index === 0 && info.creators.length) {
        const creators = new CreatorsField(info.creators, role => Schema.label(schema, "creators", role), this.#choose);
        creators.addListener("edited", () => this.#edited("creators"));
        add(this.tr("Persons"), creators, "creators");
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

    const tags = new qx.ui.form.TextArea().set({ minimalLineHeight: 2, autoSize: true, placeholder: this.tr("One per line") });
    tags.addListener("changeValue", () => this.#edited("tags"));
    add(this.tr("Tags"), tags, "tags");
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
   * @param {(label: string, widget: qx.ui.core.Widget, id: string, link?: qx.ui.core.Widget,
   *   choose?: qx.ui.core.Widget) => void} add
   */
  #addField(name, schema, add) {
    const long = schema.fields[name]?.kind === "long";
    const field = long ?
      new qx.ui.form.TextArea().set({ minimalLineHeight: 3, autoSize: true, maxHeight: 300 }) :
      new qx.ui.form.TextField();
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
    add(bibliograph.plugins.references.Schema.label(schema, "fields", name), field, `field-${name}`, link, choose);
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
   * @param {qx.ui.core.Widget} widget
   * @param {string} id
   * @param {boolean} editable
   */
  #own(widget, id, editable) {
    this.addOwnedQxObject(widget, id);
    this.#fields.push(widget);
    widget.setEnabled(editable);
  }

  /**
   * Shows the names that belong to identifiers
   *
   * @param {{pids: Record<string, string>, names: Record<string, string>}} item
   */
  #showLinks(item) {
    for (const part of this.#parts.keys()) {
      const [kind, name] = part.split(":");
      const id = `link-field-${name}`;
      if (kind === "field" && this.hasOwnedQxObject(id)) {
        const link = this.getQxObject(id);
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
