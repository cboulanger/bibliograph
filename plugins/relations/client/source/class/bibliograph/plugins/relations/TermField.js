/**
 * A field for a predicate. Users choose one from the list, type a part of its name to find it, or enter the address of any
 * other predicate.
 *
 * @typedef {bibliograph.plugins.relations.Vocabulary.OfferedTerm} OfferedTerm
 */
@qx.decorator.Class({
  events: {
    /** The user has chosen another predicate, or has begun to type. The data is the address, or null */
    changeIri: "qx.event.type.Data"
  },
  include: [qx.locale.MTranslation]
})
class TermField extends qx.ui.form.ComboBox {
  #vocabulary;
  #terms;

  /** @type {bibliograph.plugins.relations.Badge} */
  #badge;

  /** @type {string|null} address of the chosen predicate, null while the user types */
  #iri = null;

  /** @type {string|null} the predicate from before the user began to type, null if the user is not typing */
  #before = null;

  /** @type {bibliograph.plugins.relations.TermItem|null} what Enter would choose */
  #candidate = null;

  /**
   * @param {bibliograph.plugins.relations.Vocabulary} vocabulary
   * @param {OfferedTerm[]} terms what the list contains
   */
  constructor(vocabulary, terms) {
    super();
    this.#vocabulary = vocabulary;
    this.#terms = terms;
    this.set({ maxListHeight: 400, placeholder: this.tr("Type to search, or enter an address") });
    this.#badge = new bibliograph.plugins.relations.Badge("");
    this._addBefore(this.#badge, this.getChildControl("button"));
    // The whole field shows the focus, so the button need not
    this.getChildControl("button").setDecorator(null);
    terms.forEach(term => this.add(new bibliograph.plugins.relations.TermItem(term)));
    const field = this.getChildControl("textfield");
    field.addListener("input", event => this.#search(event.getData()));
    // So that typing replaces what was chosen
    field.addListener("tap", () => this.#iri && this.selectAllText());
    field.addListener("blur", () => this.#finish());
  }

  /** @returns {string} the address of the predicate, or what the user has entered if it is none */
  getIri() {
    return this.#iri ?? this.#vocabulary.expand(this.getValue() ?? "");
  }

  /**
   * @param {string} iri need not be in the list
   */
  setIri(iri) {
    const term = this.#terms.find(each => each.iri === iri);
    this.#iri = iri || null;
    this.#before = null;
    this.setValue(term?.label ?? this.#vocabulary.short(iri));
    this.#badge.setAcronym(term?.acronym ?? "");
    this.setToolTipText(iri || null);
    this.fireDataEvent("changeIri", this.#iri);
  }

  /**
   * Shows what fits to the text
   *
   * @param {string} text that the user has typed
   */
  #search(text) {
    if (this.#before === null) {
      this.#before = this.#iri ?? "";
      this.#iri = null;
      this.#badge.setAcronym("");
      this.setToolTipText(null);
      this.fireDataEvent("changeIri", null);
    }
    if (this.#filter(text)) {
      this.open();
    } else {
      this.close();
    }
  }

  /**
   * @param {string} text empty for all entries
   * @returns {boolean} whether there are any
   */
  #filter(text) {
    const list = this.getChildControl("list");
    const found = bibliograph.plugins.relations.Vocabulary.find(this.#terms, text);
    const items = list.getChildren();
    items.forEach(item => item.setVisibility(found.includes(item.getModel()) ? "visible" : "excluded"));
    const wanted = text ? found[0] : this.#terms.find(({ iri }) => iri === this.#iri);
    const item = items.find(each => each.getModel() === wanted);
    if (item) {
      list.setSelection([item]);
      list.scrollChildIntoView(item);
    } else {
      list.resetSelection();
    }
    return found.length > 0;
  }

  /** The user leaves the field: a complete name counts as chosen */
  #finish() {
    if (this.#before === null) {
      return;
    }
    const text = (this.getValue() ?? "").trim();
    const terms = this.#terms.filter(({ label }) => label.toLowerCase() === text.toLowerCase());
    if (terms.length === 1) {
      this.setIri(terms[0].iri);
    }
  }

  // The base class compares names, which can be the same in two vocabularies

  /**
   * @param {qx.event.type.KeySequence} event
   */
  _onKeyPress(event) {
    const key = event.getKeyIdentifier();
    const isOpen = this.getChildControl("popup").isVisible();
    if (key === "Tab") {
      // Goes on to the next field, and takes along what was found
      if (isOpen && this.#before !== null) {
        this._setPreselectedItem();
      }
      this.close();
      return;
    }
    if (key === "Escape" && isOpen && this.#before !== null) {
      this.setIri(this.#before);
    }
    super._onKeyPress(event);
  }

  /** Chooses the selected entry of the list */
  _setPreselectedItem() {
    if (this.#candidate) {
      this.setIri(this.#candidate.getModel().iri);
    }
  }

  /**
   * @param {qx.event.type.Pointer} event
   */
  _onListPointerDown(event) {
    const item = event.getTarget();
    if (item instanceof bibliograph.plugins.relations.TermItem) {
      this.setIri(item.getModel().iri);
    }
  }

  /**
   * @param {qx.event.type.Data} event
   */
  _onListChangeSelection(event) {
    this.#candidate = event.getData()[0] ?? null;
    this.getChildControl("textfield").setAriaAttribute("activedescendant", this.#candidate);
  }

  /**
   * @param {qx.event.type.Data} event
   */
  _onPopupChangeVisibility(event) {
    super._onPopupChangeVisibility(event);
    if (event.getData() === "visible") {
      this.#filter(this.#before === null ? "" : (this.getValue() ?? ""));
    }
  }

  /**
   * @param {qx.event.type.Data} event
   */
  _onTextFieldChangeValue(event) {
    this.fireDataEvent("changeValue", event.getData(), event.getOldData());
  }
}
