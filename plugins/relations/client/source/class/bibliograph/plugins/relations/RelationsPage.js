/**
 * The page "Relations" of the editor: the relations of the item at the left, and what is linked with it at the right. Items from
 * the table can be dropped here.
 *
 * The relations of each kind are a group that can be folded. Kinds that another plugin shows elsewhere are folded at first.
 *
 * Object IDs: `add`, the buttons and sections of other plugins, `relation-<number>` with `edit` and `remove`, `empty`, and
 * `incoming-<number>`. Each group has `heading-<number>` and, if its relations are shown elsewhere too, `elsewhere-<number>`,
 * at the right `incoming-heading-<number>` and `incoming-elsewhere-<number>`. The parts of the relations are described in
 * {@link bibliograph.plugins.relations.RelationRow}.
 *
 * @typedef {bibliograph.plugins.references.Statements.Statement} Statement
 * @typedef {{state: "known"|"trashed"|"missing"|"hidden", library: string, library_name: string, key: string, label: string}} Target
 * @typedef {{items: Record<string, Target>, names: Record<string, string>,
 *   incoming: Array<{source: Target, statement: Statement}>, closed: Record<string, number>}} Links
 * @typedef {{label: string, show: () => unknown}} Elsewhere
 * @typedef {{predicate: string, outgoing: Elsewhere, incoming: Elsewhere}} Folded
 */
@qx.decorator.Class({
  events: { add: "qx.event.type.Data", edit: "qx.event.type.Data", remove: "qx.event.type.Data", open: "qx.event.type.Data", fold: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class RelationsPage extends qx.ui.container.Scroll {
  #own = new qx.ui.container.Composite(new qx.ui.layout.VBox());
  #sections = new qx.ui.container.Composite(new qx.ui.layout.VBox());
  #others = new qx.ui.container.Composite(new qx.ui.layout.VBox());
  #buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
  #otherButtons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));

  /** @type {qx.ui.core.Widget[]} widgets with an object ID that are created again for each item */
  #shown = [];

  /** @type {string|null} key of the item */
  #key = null;

  #editable = false;

  /** @type {Folded[]} kinds of relations that are shown elsewhere */
  #folded = [];

  /** @type {Map<string, boolean>} which groups the user has opened or closed. This stays for the next items */
  #opened = new Map();

  constructor() {
    super();
    const columns = new qx.ui.container.Composite(new qx.ui.layout.HBox(20)).set({ padding: 10 });
    const left = new qx.ui.container.Composite(new qx.ui.layout.VBox(8)).set({ width: 300 });
    left.add(this.#sections);
    left.add(this.#own);
    this.#buttons.add(this.getQxObject("add"));
    this.#buttons.add(this.#otherButtons);
    left.add(this.#buttons);
    columns.add(left, { flex: 3 });
    columns.add(this.#others.set({ width: 200 }), { flex: 2 });
    this.add(columns);

    const { ITEMS } = bibliograph.plugins.references.api;
    this.setDroppable(true);
    this.addListener("dragover", event => {
      if (!event.supportsType(ITEMS) || !this.#editable) {
        event.preventDefault();
      } else {
        bibliograph.api.showDropAction("alias");
      }
    });
    this.addListener("drop", event => {
      const keys = event.getData(ITEMS).filter(key => key !== this.#key);
      if (keys.length) {
        this.fireDataEvent("add", keys);
      }
    });
  }

  /** @returns {qx.ui.container.Composite} for buttons of other plugins */
  getButtons() {
    return this.#otherButtons;
  }

  /** @returns {qx.ui.container.Composite} for sections of other plugins, above the relations */
  getSections() {
    return this.#sections;
  }

  /**
   * @param {Folded[]} folded
   */
  setFolded(folded) {
    this.#folded = folded;
  }

  /** @returns {string[]} predicates of which the page shows nothing but the number at both sides */
  getClosed() {
    return this.#folded
      .map(({ predicate }) => predicate)
      .filter(predicate => !this.#isOpen("outgoing", predicate) && !this.#isOpen("incoming", predicate));
  }

  /**
   * @param {"outgoing"|"incoming"} side
   * @param {string} predicate
   * @returns {boolean}
   */
  #isOpen(side, predicate) {
    return this.#opened.get(`${side} ${predicate}`) ?? !this.#folded.some(each => each.predicate === predicate);
  }

  /**
   * Adds the heading of a group.
   *
   * @param {"outgoing"|"incoming"} side
   * @param {string} predicate
   * @param {number} index
   * @param {number} number
   * @param {bibliograph.plugins.relations.Vocabulary} vocabulary
   * @returns {boolean} whether the group is open
   */
  #addGroup(side, predicate, index, number, vocabulary) {
    const isOpen = this.#isOpen(side, predicate);
    const [part, prefix] = side === "outgoing" ? [this.#own, ""] : [this.#others, "incoming-"];
    const group = new bibliograph.plugins.relations.RelationGroup({
      label: vocabulary.label(predicate, side === "incoming"),
      toolTip: predicate,
      number,
      isOpen,
      acronym: vocabulary.acronym(predicate),
      elsewhere: this.#folded.find(each => each.predicate === predicate)?.[side] ?? null
    });
    group.addListener("toggle", event => {
      this.#opened.set(`${side} ${predicate}`, event.getData());
      this.fireEvent("fold");
    });
    this.#show(part, group, `${prefix}heading-${index}`, group.getHeading());
    if (group.getLink()) {
      this.#name(group.getLink(), `${prefix}elsewhere-${index}`);
    }
    return isOpen;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("add")
  addRelationButton() {
    const button = new qx.ui.form.Button(this.tr("Add relation"));
    button.addListener("execute", () => this.fireDataEvent("add", []));
    return button;
  }

  /**
   * @param {string} key of the item
   * @param {Statement[]} statements
   * @param {Links|null} links null while they are loaded
   * @param {bibliograph.plugins.relations.Vocabulary} vocabulary
   * @param {boolean} editable
   */
  showItem(key, statements, links, vocabulary, editable) {
    this.#key = key;
    this.#editable = editable;
    this.clear();
    this.#buttons.setVisibility(editable ? "visible" : "excluded");
    // The same predicates together, in the order in which they occur first
    const predicates = [...new Set(statements.map(({ predicate }) => predicate))];
    let number = 0;
    predicates.forEach((predicate, index) => {
      const same = statements.filter(each => each.predicate === predicate);
      if (this.#addGroup("outgoing", predicate, index, same.length, vocabulary)) {
        same.forEach(statement => this.#show(this.#own, this.#row(statement, links, vocabulary), `relation-${number++}`));
      }
    });
    if (!statements.length) {
      const hint = editable ? this.tr("No relations yet. You can also drag items from the table to this page.") : this.tr("No relations");
      this.#show(this.#own, new qx.ui.basic.Label(hint).set({ rich: true, textColor: "text-muted" }), "empty");
    }
    this.#others.add(RelationsPage.#heading(this.tr("Linked from")));
    const incoming = links?.incoming ?? [];
    const closed = links?.closed ?? {};
    const kinds = [...new Set([...incoming.map(({ statement }) => statement.predicate), ...Object.keys(closed)])];
    // In an order that stays the same when a group is opened
    kinds.sort((one, other) => vocabulary.label(one, true).localeCompare(vocabulary.label(other, true)));
    let place = 0;
    kinds.forEach((predicate, index) => {
      const same = incoming.filter(({ statement }) => statement.predicate === predicate);
      if (this.#addGroup("incoming", predicate, index, closed[predicate] ?? same.length, vocabulary)) {
        same.forEach(each => this.#show(this.#others, this.#incomingRow(each, links, vocabulary), `incoming-${place++}`));
      }
    });
    if (links && !kinds.length) {
      this.#others.add(new qx.ui.basic.Label(this.tr("Nothing")).set({ textColor: "text-muted" }));
    }
  }

  /**
   * @param {{source: Target, statement: Statement}} incoming
   * @param {Links} links
   * @param {bibliograph.plugins.relations.Vocabulary} vocabulary
   * @returns {bibliograph.plugins.relations.RelationRow}
   */
  #incomingRow({ source, statement }, links, vocabulary) {
    const about = statement.subject ? this.#nameOf(statement.subject, links) : "";
    const notes = [about && this.tr("About: %1", about), ...this.#notes(source, statement, links, vocabulary)];
    return new bibliograph.plugins.relations.RelationRow({
      label: source.label || source.key,
      note: notes.filter(Boolean).join(" · "),
      open: () => this.fireDataEvent("open", source)
    });
  }

  /** Removes what is shown */
  clear() {
    this.#shown.forEach(widget => this.removeOwnedQxObject(widget));
    this.#shown = [];
    [this.#own, this.#others].forEach(part => part.removeAll().forEach(widget => widget.destroy()));
  }

  /**
   * @param {Statement} statement
   * @param {Links|null} links
   * @param {bibliograph.plugins.relations.Vocabulary} vocabulary
   * @returns {bibliograph.plugins.relations.RelationRow}
   */
  #row(statement, links, vocabulary) {
    const { kind, object, subject } = statement;
    const target = kind === "item" ? links?.items[object] : null;
    const name = kind === "iri" ? links?.names[object] : "";
    // Addresses can come from imported files, so nothing but web addresses may be opened
    const isAddress = kind === "iri" && /^https?:\/\//.test(object);
    const isKnown = target?.state === "known" || target?.state === "trashed";
    const missing = { missing: this.tr("Deleted item"), hidden: this.tr("Item in a library that you cannot open") }[target?.state];
    const notes = [
      subject && this.tr("About: %1", this.#nameOf(subject, links)),
      name && object,
      statement.language,
      ...this.#notes(target, statement, links, vocabulary)
    ];
    const row = new bibliograph.plugins.relations.RelationRow({
      label: missing ?? (target?.label || name || object),
      note: notes.filter(Boolean).join(" · "),
      isProblem: Boolean(missing),
      open: isKnown ? () => this.fireDataEvent("open", target) : isAddress ? () => window.open(object, "_blank", "noopener") : null,
      toolTip: isAddress ? this.tr("Open %1", object) : ""
    });
    if (this.#editable) {
      row.addButton("edit", "@BootstrapIcons/pencil/14", this.tr("Edit relation"), () => this.fireDataEvent("edit", statement));
      row.addButton("remove", "@BootstrapIcons/x-lg/14", this.tr("Remove relation"), () => this.fireDataEvent("remove", statement));
    }
    return row;
  }

  /**
   * What is known about a relation in addition
   *
   * @param {Target|null|undefined} target
   * @param {Statement} statement
   * @param {Links|null} links
   * @param {bibliograph.plugins.relations.Vocabulary} vocabulary
   * @returns {string[]}
   */
  #notes(target, { qualifiers }, links, vocabulary) {
    const { Period } = bibliograph.plugins.relations;
    const [start, end] = [Period.START, Period.END].map(predicate => Period.text(qualifiers, predicate));
    const period = start && end ? this.tr("from %1 until %2", start, end) : start ? this.tr("from %1", start) : end && this.tr("until %1", end);
    const others = qualifiers
      .filter(({ predicate }) => ![Period.START, Period.END].includes(predicate))
      .map(({ predicate, object }) => `${vocabulary.label(predicate)}: ${this.#nameOf(object, links)}`);
    return [period, ...others, target?.library_name, target?.state === "trashed" && this.tr("in the trash")];
  }

  /**
   * @param {string} object
   * @param {Links|null} links
   * @returns {string} the name of an item or an address, or the object itself
   */
  #nameOf(object, links) {
    return links?.names[object] || links?.items[object]?.label || object;
  }

  /**
   * @param {qx.ui.container.Composite} part
   * @param {qx.ui.core.Widget} widget
   * @param {string} id
   * @param {qx.ui.core.Widget} [named] the part of the widget that has the ID
   */
  #show(part, widget, id, named = widget) {
    this.#name(named, id);
    part.add(widget);
  }

  /**
   * @param {qx.ui.core.Widget} widget one that exists only for the present item
   * @param {string} id
   */
  #name(widget, id) {
    this.addOwnedQxObject(widget, id);
    this.#shown.push(widget);
  }

  /**
   * @param {string} text
   * @returns {qx.ui.basic.Label}
   */
  static #heading(text) {
    return new qx.ui.basic.Label(text).set({ font: "bold", paddingTop: 6 });
  }
}
