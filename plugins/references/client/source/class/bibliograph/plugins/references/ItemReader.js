/**
 * An item as a page to read, for everybody who cannot change it: only what is filled in, as text that can be selected.
 *
 * Object IDs: `type`, `title`, `creator-<n>`, `field-<name>`, `holding-<n>` with `call-number-<n>`, and `tags`, see
 * {@link bibliograph.plugins.references.TagsField}. Linked names are {@link bibliograph.plugins.references.LinkedName}, all others
 * labels.
 */
@qx.define.Class({ include: [qx.locale.MTranslation] })
class ItemReader extends qx.ui.container.Composite {
  /** Long lines are hard to read */
  static #WIDTH = 800;

  /** @type {string} what is shown */
  #shown = "";

  /** @type {qx.ui.core.Widget[]} the parts that have an object ID */
  #owned = [];

  /** @type {qx.ui.container.Composite|null} pairs of a label and a value */
  #grid = null;

  #row = 0;

  constructor() {
    super(new qx.ui.layout.VBox(8));
    this.set({ padding: [14, 18], maxWidth: ItemReader.#WIDTH });
  }

  /**
   * @param {bibliograph.plugins.references.Draft.Item & {names: Record<string, string>}} item
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {(pid: string) => string} fileOf the name of the authority file to which an identifier belongs
   */
  show(item, schema, fileOf) {
    const { Schema, Holdings, TagsField } = bibliograph.plugins.references;
    const pids = [...item.creators, ...Object.values(item.pids).map(each => ({ pids: each }))].flatMap(each => each.pids ?? []);
    const { type, fields, creators, tags, names, statements } = item;
    const shown = JSON.stringify([type, fields, creators, tags, names, statements, pids.map(fileOf), qx.locale.Manager.getInstance().getLocale()]);
    if (shown === this.#shown) {
      return;
    }
    this.#clear();
    this.#shown = shown;

    this.#addPart("type", new qx.ui.basic.Label(Schema.label(schema, "types", type)).set({ textColor: "text-muted" }));
    const known = schema.types[type]?.fields ?? [];
    // Those that the schema does not know come from another system
    const filled = [...known, ...Object.keys(fields).filter(name => !known.includes(name))].filter(name => fields[name]);
    const isTitle = name => (schema.fields[name]?.base ?? name) === "title";
    const isLong = name => schema.fields[name]?.kind === "long";
    filled.filter(isTitle).forEach(name => this.#addPart("title", ItemReader.#text(fields[name]).set({ font: "headline" })));

    this.#grid = new qx.ui.container.Composite(new qx.ui.layout.Grid(12, 5));
    this.#grid.getLayout().setColumnFlex(1, 1);
    this.#grid.getLayout().setColumnMaxWidth(0, 160);
    this.add(this.#grid);
    creators.forEach((creator, index) => {
      const { role } = creator;
      const label = role === creators[index - 1]?.role ? "" : Schema.label(schema, "creators", role);
      const printed = [creator.family, creator.given].filter(Boolean).join(", ");
      this.#addRow(`creator-${index}`, label, this.#name(creator.pids, creator.name, printed, fileOf));
    });
    const holdings = Holdings.read(statements);
    const isElsewhere = name => isTitle(name) || isLong(name) || (holdings.length && Holdings.FIELDS.includes(name));
    for (const name of filled.filter(each => !isElsewhere(each))) {
      const address = ItemReader.#addressOf(name, fields[name], schema);
      const value = address ? ItemReader.#link(address, fields[name]) : this.#name(item.pids[name], names[name], fields[name], fileOf);
      this.#addRow(`field-${name}`, Schema.label(schema, "fields", name), value);
    }
    holdings.forEach(({ name, pid, callNumber }, index) => {
      const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(12));
      const holder = this.#name(pid ? [pid] : [], name, name, fileOf);
      const number = ItemReader.#text(callNumber);
      line.add(holder, { flex: 1 });
      line.add(number, { flex: 1 });
      this.#own(`holding-${index}`, holder);
      this.#own(`call-number-${index}`, number);
      this.#addRow(null, index ? "" : Schema.label(schema, "fields", Holdings.FIELDS[0]), line);
    });
    this.#grid.setVisibility(this.#row ? "visible" : "excluded");

    for (const name of filled.filter(each => isLong(each) && !isTitle(each))) {
      this.#addHeading(Schema.label(schema, "fields", name));
      this.#addPart(`field-${name}`, ItemReader.#text(fields[name]));
    }
    if (tags.length) {
      const badges = new TagsField(false);
      badges.setTags(tags);
      this.#addHeading(this.tr("Tags"));
      this.#addPart("tags", badges);
    }
  }

  /** Removes everything */
  #clear() {
    this.#owned.forEach(widget => this.removeOwnedQxObject(widget));
    this.#owned = [];
    this.#row = 0;
    this.removeAll().forEach(widget => widget.destroy());
  }

  /**
   * @param {string} id
   * @param {qx.ui.core.Widget} widget
   */
  #own(id, widget) {
    this.addOwnedQxObject(widget, id);
    this.#owned.push(widget);
  }

  /**
   * @param {string} id
   * @param {qx.ui.core.Widget} widget
   */
  #addPart(id, widget) {
    this.#own(id, widget);
    this.add(widget);
  }

  /**
   * @param {string|qx.locale.LocalizedString} text
   */
  #addHeading(text) {
    this.add(new qx.ui.basic.Label(text).set({ font: "bold", paddingTop: 6 }));
  }

  /**
   * @param {string|null} id null if the parts of the value have IDs
   * @param {string} label
   * @param {qx.ui.core.Widget} value
   */
  #addRow(id, label, value) {
    if (id) {
      this.#own(id, value);
    }
    this.#grid.add(new qx.ui.basic.Label(label).set({ rich: true, textColor: "text-muted" }), { row: this.#row, column: 0 });
    this.#grid.add(value, { row: this.#row++, column: 1 });
  }

  /**
   * @param {string[]|undefined} pids
   * @param {string|undefined} name that belongs to the identifiers
   * @param {string} printed
   * @param {(pid: string) => string} fileOf
   * @returns {qx.ui.core.Widget} a linked name if there are identifiers, otherwise a label
   */
  #name(pids, name, printed, fileOf) {
    if (!pids?.length) {
      return ItemReader.#text(printed);
    }
    const linked = new bibliograph.plugins.references.LinkedName(fileOf, { showsAll: true }).set({ minHeight: 0 });
    linked.show(pids, name || printed, printed);
    return linked;
  }

  /**
   * @param {string} text
   * @returns {qx.ui.basic.Label}
   */
  static #text(text) {
    const html = text.split("\n").map(line => qx.bom.String.escape(line)).join("<br>");
    return new qx.ui.basic.Label(html).set({ rich: true, wrap: true, selectable: true });
  }

  /**
   * @param {string} name of a field
   * @param {string} value
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @returns {string|null} what a link should open. Values can come from imported files, so nothing but web addresses
   */
  static #addressOf(name, value, schema) {
    if (/^https?:\/\//i.test(value)) {
      return schema.fields[name]?.kind === "url" || name === "DOI" ? value : null;
    }
    return name === "DOI" && value.startsWith("10.") ? `https://doi.org/${encodeURI(value)}` : null;
  }

  /**
   * @param {string} address
   * @param {string} text
   * @returns {qx.ui.basic.Label}
   */
  static #link(address, text) {
    const { escape } = qx.bom.String;
    const html = `<a href="${escape(address)}" target="_blank" rel="noopener noreferrer" style="color: inherit; overflow-wrap: anywhere">${escape(text)}</a>`;
    return new qx.ui.basic.Label(html).set({ rich: true, wrap: true, selectable: true, textColor: "link" });
  }
}
