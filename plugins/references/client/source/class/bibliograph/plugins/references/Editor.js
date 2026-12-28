/**
 * The form for one item, built from the schema of the library. Changes are saved when the user leaves a field.
 *
 * Object IDs:
 *
 * - `title`: persons, year and title of the item, above the form
 * - `message`: what is selected, and whether saving was successful
 * - `main`: the page with the fields `type`, `creators` and `field-<name>`. `linked-field-<name>` replaces a field with a
 *   linked name, see {@link bibliograph.plugins.references.LinkedName}, and `links-field-<name>` is the button to edit links
 * - `about`: the page with long texts, also `field-<name>`, and `tags`, see {@link bibliograph.plugins.references.TagsField}
 * - `notes`, `attachments`: pages with a list, see {@link bibliograph.plugins.references.ChildrenPage}
 * - `toolbar`: below the form, with `main`, `about`, `notes` and `attachments`, which show the pages
 * - the pages of other plugins have the ID of the contribution, and so have their buttons below `toolbar`
 */
@qx.decorator.Class({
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

  /** @type {qx.ui.container.Composite} the fields of the page `main` */
  #form;

  /** @type {qx.ui.container.Composite} the long texts of the page `about` */
  #texts;

  /** @type {qx.ui.container.Composite} the tags on the page `about` */
  #tags;

  /** @type {{notes: bibliograph.plugins.references.ChildrenPage, attachments: bibliograph.plugins.references.ChildrenPage}} */
  #children;

  /** @type {qx.ui.container.Stack} */
  #pages = new qx.ui.container.Stack();

  /** @type {qx.ui.form.RadioGroup} the buttons that show the pages */
  #buttons = new qx.ui.form.RadioGroup();

  /** @type {Page[]} what other plugins contribute */
  #others = [];

  /** @type {qx.ui.core.Widget[]} the widgets of the form that have an object ID */
  #fields = [];

  /**
   * The fields with names that can be linked
   *
   * @type {Map<string, {field: qx.ui.form.AbstractField, linked: bibliograph.plugins.references.LinkedName}>}
   */
  #names = new Map();

  /** @type {bibliograph.plugins.references.Editor.Linker} */
  #linker = Editor.#linkerOf(null, []);

  /** Whether the program is filling in the fields */
  #filling = false;

  /**
   * @param {{notes: bibliograph.plugins.references.ChildrenPage, attachments: bibliograph.plugins.references.ChildrenPage}} children
   *   pages that this one then owns
   */
  constructor(children) {
    super(new qx.ui.layout.VBox());
    this.set({ minWidth: 300, minHeight: 100 });
    this.#children = children;
    const header = new qx.ui.toolbar.ToolBar();
    header.add(this.getQxObject("title"), { flex: 1 });
    this.add(header);
    this.add(this.getQxObject("message"));
    this.#pages.add(this.getQxObject("main"));
    this.#pages.add(this.getQxObject("about"));
    for (const [id, page] of Object.entries(children)) {
      this.#pages.add(page);
      this.addOwnedQxObject(page, id);
    }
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
    // Texts get more space than tags
    [[this.#texts, 2], [this.#tags, 1]].forEach(([column, flex]) => {
      column.setWidth(100 * flex);
      columns.add(column, { flex });
    });
    return new qx.ui.container.Scroll(columns);
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.decorator.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    this.#addPageButton(toolbar, "main", this.tr("Main"));
    this.#addPageButton(toolbar, "about", this.tr("About"));
    this.#addPageButton(toolbar, "notes", this.tr("Notes"));
    this.#addPageButton(toolbar, "attachments", this.tr("Attachments"));
    this.#buttons.addListener("changeSelection", event =>
      this.#pages.setSelection([this.getQxObject(event.getData()[0].getModel())])
    );
    return toolbar;
  }

  /**
   * @param {qx.ui.toolbar.ToolBar} toolbar
   * @param {string} id of the page
   * @param {string} label
   */
  #addPageButton(toolbar, id, label) {
    const button = new qx.ui.toolbar.RadioButton(label);
    button.setModel(id);
    this.#buttons.add(button);
    toolbar.add(button);
    toolbar.addOwnedQxObject(button, id);
  }

  /** @returns {qx.ui.container.Stack} the container of the pages */
  getPages() {
    return this.#pages;
  }

  /**
   * Offers the pages of other plugins. Their widgets are in the container already.
   *
   * @typedef {{id: string, label: string, show: (item: object|null, editable: boolean, setNumber: (number: number) => void) => void,
   *   isOffered: (schema: bibliograph.plugins.references.Schema.SchemaData) => boolean}} Page
   * @param {Page[]} pages
   */
  setOtherPages(pages) {
    const toolbar = this.getQxObject("toolbar");
    for (const { id } of this.#others.filter(page => !pages.includes(page))) {
      const button = toolbar.getQxObject(id);
      this.#showMain(button);
      this.#buttons.remove(button);
      toolbar.removeOwnedQxObject(button);
      button.destroy();
    }
    pages.filter(page => !this.#others.includes(page)).forEach(({ id, label }) => this.#addPageButton(toolbar, id, label));
    this.#others = [...pages];
  }

  /**
   * Shows the first page if the present one goes away
   *
   * @param {qx.ui.toolbar.RadioButton} button of the page that goes away
   */
  #showMain(button) {
    if (this.#buttons.isSelected(button)) {
      this.#buttons.setSelection([this.getQxObject("toolbar").getQxObject("main")]);
    }
  }

  /**
   * Shows the item on the pages of other plugins, as far as the library has them
   *
   * @param {bibliograph.plugins.references.Draft.Item} item
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {boolean} editable
   */
  #showOthers(item, schema, editable) {
    for (const { id, isOffered, show } of this.#others) {
      const offered = isOffered(schema);
      this.#offer(id, offered);
      show(offered ? item : null, editable, number => this.#item?.key === item.key && this.#showNumber(id, number));
    }
  }

  /**
   * Shows beside the name of a page of another plugin how much is on it
   *
   * @param {string} id
   * @param {number} number
   */
  #showNumber(id, number) {
    const page = this.#others.find(other => other.id === id);
    const button = this.getQxObject("toolbar").getQxObject(id);
    button?.setLabel(number ? `${page.label} (${number})` : page.label);
  }

  /**
   * Shows a page, if the library has it
   *
   * @param {string} id of the page, for example `main`
   */
  showPage(id) {
    const button = this.getQxObject("toolbar").getQxObject(id);
    if (button?.isVisible()) {
      this.#buttons.setSelection([button]);
    }
  }

  /**
   * Shows the button of a page, or hides it if the library does not have the page
   *
   * @param {string} id
   * @param {boolean} offered
   */
  #offer(id, offered) {
    const button = this.getQxObject("toolbar").getQxObject(id);
    button.setVisibility(offered ? "visible" : "excluded");
    if (!offered) {
      this.#showMain(button);
    }
  }

  /**
   * Shows beside the names of the pages how many notes and attachments the item has
   *
   * @param {number} notes
   * @param {number} attachments
   */
  showNumbers(notes, attachments) {
    const toolbar = this.getQxObject("toolbar");
    toolbar.getQxObject("notes").setLabel(notes ? this.tr("Notes (%1)", notes) : this.tr("Notes"));
    toolbar.getQxObject("attachments").setLabel(attachments ? this.tr("Attachments (%1)", attachments) : this.tr("Attachments"));
  }

  /** Removes the notes and attachments, which are loaded separately */
  #clearChildren() {
    Object.values(this.#children).forEach(page => page.clear());
    this.showNumbers(0, 0);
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
   * Sets how users link names. The form is built again when `show` is called next, also for the same item.
   *
   * @typedef {{printed: string[], kind: string, pids: string[], editable: boolean}} LinksOptions
   * @typedef {{printed: string[], pids: string[], name: string}} Links
   * @typedef {(options: LinksOptions) => Promise<Links|null>} EditLinks
   * @typedef {{edit: EditLinks|null, label: (pid: string) => string}} Linker
   * @param {EditLinks|null} edit null removes the buttons
   * @param {Array<{prefix: string, label: string}>} files authority files, by the beginning of their identifiers
   */
  setLinker(edit, files) {
    this.#linker = Editor.#linkerOf(edit, files);
    this.#built = "";
  }

  /**
   * @param {EditLinks|null} edit
   * @param {Array<{prefix: string, label: string}>} files
   * @returns {Linker}
   */
  static #linkerOf(edit, files) {
    return { edit, label: pid => bibliograph.plugins.references.LinkedName.fileOf(pid, files) };
  }

  /** Removes the form */
  clear() {
    this.#item = null;
    this.getQxObject("title").setValue("");
    this.#clearChildren();
    this.#others.forEach(({ id, show }) => {
      show(null, false, () => {});
      this.#showNumber(id, 0);
    });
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
    const isEmpty = other || !this.#built;
    if (other) {
      this.#others.forEach(({ id }) => this.#showNumber(id, 0));
    }
    const form = JSON.stringify([item.type, editable, Object.keys(item.fields).filter(name => !schema.types[item.type]?.fields.includes(name))]);
    if (form !== this.#built) {
      this.#build(item, schema, editable);
      this.#built = form;
    }
    this.#item = item;
    this.#filling = true;
    const { Draft } = bibliograph.plugins.references;
    for (const [part, entry] of this.#parts) {
      if (isEmpty) {
        entry.saving = 0;
      }
      if (isEmpty || (!entry.saving && Draft.equal(entry.get(), entry.shown))) {
        entry.set(item, isEmpty);
        entry.shown = Draft.part(item, part);
        entry.widget.setValid?.(true);
      }
    }
    this.#filling = false;
    this.#showLinks(item, editable);
    this.#offer("notes", Boolean(schema.types.note));
    this.#offer("attachments", Boolean(schema.types.attachment));
    this.#showOthers(item, schema, editable);
    this.getQxObject("title").setValue(bibliograph.plugins.references.Schema.describe(schema, item));
    this.#pages.show();
    this.getQxObject("toolbar").show();
    if (other) {
      // They are loaded separately
      this.#clearChildren();
      this.#pages.getChildren().forEach(page => page.scrollToY?.(0));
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
    this.#names.clear();
    [this.#form, this.#texts, this.#tags].forEach(part => part.removeAll().forEach(widget => widget.destroy()));
    this.#parts.clear();
    const info = schema.types[item.type] ?? { fields: [], creators: [] };
    // Fields that the schema does not know, from another system
    const names = [...info.fields, ...Object.keys(item.fields).filter(name => !info.fields.includes(name))];
    const [main, about] = [this.getQxObject("main"), this.getQxObject("about")];
    let row = 0;
    let column = 0;
    const add = (label, widget, id, { isWide = false, isEnabled = editable, linked, edit } = {}) => {
      if (isWide && column) {
        row++;
        column = 0;
      }
      const text = new qx.ui.basic.Label(label).set({ rich: true, textAlign: "right", paddingTop: 4, buddy: widget });
      this.#form.add(text, { row, column });
      let cell = widget;
      if (linked) {
        cell = new qx.ui.container.Composite(new qx.ui.layout.HBox(4));
        cell.add(widget, { flex: 1 });
        cell.add(linked, { flex: 1 });
        // Viewers can open the entries too
        this.#own(main, linked, `linked-${id}`, true);
      }
      if (edit) {
        cell.add(edit);
        this.#own(main, edit, `links-${id}`, editable);
      }
      this.#own(main, widget, id, isEnabled);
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
      this.#addField(name, schema, editable, add, (...field) => addText(this.#texts, ...field));
      if (index === 0 && info.creators.length) {
        const creators = new CreatorsField(info.creators, role => Schema.label(schema, "creators", role), this.#linker, editable);
        creators.addListener("edited", () => this.#edited("creators"));
        add(this.tr("Persons"), creators, "creators", { isWide: true, isEnabled: true });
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
    const tags = new bibliograph.plugins.references.TagsField(editable);
    tags.addListener("edited", () => this.#edited("tags"));
    this.#tags.add(new qx.ui.basic.Label(this.tr("Tags")).set({ buddy: editable ? tags.getQxObject("add") : null }));
    this.#tags.add(tags);
    // Viewers get badges without buttons instead of a disabled field
    this.#own(about, tags, "tags", true);
    this.#parts.set("tags", {
      widget: tags,
      shown: null,
      saving: 0,
      get: () => tags.getTags(),
      set: ({ tags: value }, isOther) => {
        tags.setTags(value);
        if (isOther) {
          tags.clearInput();
        }
      }
    });
  }

  /**
   * @param {string} name
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {boolean} editable
   * @param {(label: string, widget: qx.ui.core.Widget, id: string, options: {isWide: boolean, isEnabled?: boolean,
   *   linked?: qx.ui.core.Widget, edit?: qx.ui.core.Widget}) => void} add
   * @param {(label: string, widget: qx.ui.core.Widget, id: string) => void} addText
   */
  #addField(name, schema, editable, add, addText) {
    const { Schema } = bibliograph.plugins.references;
    const long = schema.fields[name]?.kind === "long";
    const field = long ? new qx.ui.form.TextArea() : new qx.ui.form.TextField();
    const part = `field:${name}`;
    field.addListener("changeValue", () => this.#edited(part));
    let linked;
    let edit;
    const kind = schema.fields[name]?.names;
    if (kind && !long) {
      linked = new bibliograph.plugins.references.LinkedName(this.#linker.label);
      linked.addListener("unlink", () => this.#changeLinks(name, { printed: [this.#parts.get(part).get()], pids: [] }));
      linked.getQxObject("unlink").setVisibility(editable && !this.#linker.edit ? "visible" : "excluded");
      this.#names.set(name, { field, linked });
      if (this.#linker.edit) {
        edit = new qx.ui.form.Button("…").set({ toolTipText: this.tr("Links of this name"), padding: [0, 6] });
        edit.addListener("execute", () => this.#editLinks(name, kind, editable));
      }
    }
    const label = Schema.label(schema, "fields", name);
    if (long) {
      addText(label, field, `field-${name}`);
    } else {
      add(label, field, `field-${name}`, { isWide: Schema.isWide(schema, name), linked, edit });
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
   * Lets the user edit the links and the printed name of a field
   *
   * @param {string} name of the field
   * @param {string} kind
   * @param {boolean} editable
   * @returns {Promise<void>}
   */
  async #editLinks(name, kind, editable) {
    const { key } = this.#item;
    const { field } = this.#names.get(name);
    const printed = [this.#parts.get(`field:${name}`).get()];
    const result = await this.#linker.edit({ printed, kind, pids: this.#item.pids[name] ?? [], editable });
    if (result && this.#item?.key === key && !field.isDisposed()) {
      this.#changeLinks(name, result);
    }
  }

  /**
   * Announces other links and another printed name as one change, so that no version in between is saved
   *
   * @param {string} name of the field
   * @param {{printed: string[], pids: string[]}} links
   */
  #changeLinks(name, { printed: [text], pids }) {
    const { Draft } = bibliograph.plugins.references;
    const entry = this.#parts.get(`field:${name}`);
    const changes = {};
    if (text !== entry.get()) {
      this.#filling = true;
      this.#names.get(name).field.setValue(text);
      this.#filling = false;
      changes[`field:${name}`] = { from: entry.shown, to: text };
      entry.shown = text;
      entry.saving++;
    }
    const from = Draft.part(this.#item, `pid:${name}`);
    if (!Draft.equal(from, pids)) {
      changes[`pid:${name}`] = { from, to: pids };
    }
    if (Object.keys(changes).length) {
      this.fireDataEvent("edited", changes);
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
   * Shows the linked names in place of the fields
   *
   * @param {bibliograph.plugins.references.Draft.Item & {names: Record<string, string>}} item
   * @param {boolean} editable
   */
  #showLinks(item, editable) {
    for (const [name, { field, linked }] of this.#names) {
      const pids = item.pids[name] ?? [];
      const printed = (field.getValue() ?? "").trim();
      linked.show(pids, item.names[name] || printed, printed);
      field.setVisibility(pids.length ? "excluded" : "visible");
      this.getQxObject("main").getQxObject(`links-field-${name}`)?.setEnabled(editable || pids.length > 0);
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
