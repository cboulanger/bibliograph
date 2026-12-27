/**
 * The part of the window for a relation in which users say more about it, one line for each detail.
 *
 * Object IDs: `add`, and for each line `row-<number>-predicate` (see {@link bibliograph.plugins.relations.TermField}),
 * `row-<number>-value` and `row-<number>-remove`. Numbers are not used again.
 *
 * @typedef {bibliograph.plugins.relations.Qualifiers.Entry} Entry
 * @typedef {bibliograph.plugins.references.Statements.Qualifier} Qualifier
 */
@qx.decorator.Class({ include: [qx.locale.MTranslation] })
class QualifierList extends qx.ui.container.Composite {
  #vocabulary;
  #getPredicate;
  #rows = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
  #scroll = new qx.ui.container.Scroll();

  /** @type {Array<{predicate: bibliograph.plugins.relations.TermField, value: qx.ui.form.TextField, original: Qualifier|null}>} */
  #lines = [];

  #number = 0;

  /** Height of a line, and how many of them are visible at the same time */
  static LINE = 35;
  static VISIBLE_LINES = 4;

  /**
   * @param {bibliograph.plugins.relations.Vocabulary} vocabulary
   * @param {() => string} getPredicate returns the present predicate of the relation
   */
  constructor(vocabulary, getPredicate) {
    super(new qx.ui.layout.VBox(4));
    this.#vocabulary = vocabulary;
    this.#getPredicate = getPredicate;
    this.#scroll.add(this.#rows);
    this.#showLines();
    this.add(this.#scroll);
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox());
    buttons.add(this.getQxObject("add"));
    this.add(buttons);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("add")
  addDetailButton() {
    const button = new qx.ui.form.Button(this.tr("Add detail"));
    button.setToolTipText(this.tr("For example a page, a period or a source"));
    button.addListener("execute", () => {
      const used = this.getEntries().map(({ predicate }) => predicate);
      const terms = this.#vocabulary.qualifiers();
      this.#addLine(bibliograph.plugins.relations.Qualifiers.propose(terms, this.#getPredicate(), used), "", null).focus();
    });
    return button;
  }

  /**
   * @param {Qualifier[]} qualifiers what to show
   */
  setQualifiers(qualifiers) {
    qualifiers.forEach(each => this.#addLine(each.predicate, each.object, each));
  }

  /** @returns {Entry[]} */
  getEntries() {
    return this.#lines.map(({ predicate, value, original }) => ({
      predicate: predicate.getIri(),
      text: value.getValue() ?? "",
      original
    }));
  }

  /**
   * @param {string} iri
   * @param {string} text
   * @param {Qualifier|null} original
   * @returns {qx.ui.form.TextField} the field for the text
   */
  #addLine(iri, text, original) {
    const id = `row-${this.#number++}`;
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    const terms = this.#vocabulary.qualifiers();
    const predicate = new bibliograph.plugins.relations.TermField(this.#vocabulary, terms).set({ width: 190 });
    const value = new qx.ui.form.TextField(text).set({ maxLength: 1000 });
    const remove = new qx.ui.form.Button(null, "@BootstrapIcons/x-lg/14").set({ toolTipText: this.tr("Remove detail") });
    predicate.addListener("changeIri", event => {
      const isDate = terms.some(term => term.iri === event.getData() && term.isDate);
      value.setPlaceholder(isDate ? this.tr("e.g. 1990, 1990-05 or 1990?") : this.tr("Text or address"));
    });
    predicate.setIri(iri);
    const line = { predicate, value, original };
    const parts = { predicate, value, remove };
    Object.entries(parts).forEach(([part, widget]) => {
      row.add(widget, { flex: part === "value" ? 1 : 0 });
      this.addOwnedQxObject(widget, `${id}-${part}`);
    });
    remove.addListener("execute", () => {
      this.#lines = this.#lines.filter(each => each !== line);
      Object.values(parts).forEach(widget => this.removeOwnedQxObject(widget));
      row.destroy();
      this.#showLines();
    });
    this.#lines.push(line);
    this.#rows.add(row);
    this.#showLines();
    value.addListenerOnce("appear", () => this.#scroll.scrollChildIntoView(row));
    return value;
  }

  /** Takes the space from the list of items in the window. Further lines can be reached by scrolling */
  #showLines() {
    const { LINE, VISIBLE_LINES } = QualifierList;
    const height = Math.min(this.#lines.length, VISIBLE_LINES) * LINE;
    this.#scroll.set({ minHeight: height, maxHeight: height, visibility: height ? "visible" : "excluded" });
  }
}
