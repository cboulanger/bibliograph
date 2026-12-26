/**
 * The labels of predicates. Knows nothing about widgets.
 *
 * @typedef {{iri: string, labels: Record<string, string>, inverse: Record<string, string>, expects: "item"|"iri"|"text",
 *   qualifies?: boolean, is_date?: boolean}} Term
 * @typedef {{prefix: string, namespace: string, label: string, terms: Term[]}} VocabularyData
 */
@qx.decorator.Class()
class Vocabulary {
  #vocabularies;
  #language;

  /**
   * @param {VocabularyData[]} vocabularies
   * @param {string} language for example `de`
   */
  constructor(vocabularies, language) {
    this.#vocabularies = vocabularies;
    this.#language = language;
  }

  /** @returns {Array<{iri: string, label: string, short: string, expects: string}>} all predicates that are offered */
  terms() {
    return this.#all()
      .filter(term => !term.qualifies)
      .map(({ iri, expects }) => ({ iri, expects, label: this.label(iri), short: this.short(iri) }));
  }

  /** @returns {Array<{iri: string, label: string, short: string, isDate: boolean}>} predicates that say something about a relation */
  qualifiers() {
    return this.#all()
      .filter(term => term.qualifies)
      .map(({ iri }) => ({ iri, isDate: this.isDate(iri), label: this.label(iri), short: this.short(iri) }));
  }

  /**
   * @param {string} iri
   * @returns {boolean} whether the object of the predicate is a date
   */
  isDate(iri) {
    return Boolean(this.#all().find(term => term.iri === iri)?.is_date);
  }

  /**
   * @param {string} text
   * @returns {boolean} whether this is a full address. The same rule as on the server, see `Iri` in library_api.py
   */
  static isIri(text) {
    return /^[A-Za-z][A-Za-z0-9+.-]{0,30}:[^\s<>"{}|\\^`]{1,1000}$/.test(text);
  }

  /** @returns {Term[]} */
  #all() {
    return this.#vocabularies.flatMap(({ terms }) => terms);
  }

  /**
   * @param {string} iri
   * @param {boolean} [isInverse] whether the relation is read from the object, as in "is cited by"
   * @returns {string} the short form or the address itself if the predicate is not known
   */
  label(iri, isInverse = false) {
    const term = this.#all().find(each => each.iri === iri);
    const labels = isInverse ? term?.inverse : term?.labels;
    return labels?.[this.#language] ?? labels?.en ?? (isInverse ? `← ${this.short(iri)}` : this.short(iri));
  }

  /**
   * @param {string} iri
   * @returns {string} for example `cito:cites`, or the address itself if no vocabulary has this namespace
   */
  short(iri) {
    const found = this.#vocabularies.find(({ namespace }) => iri.startsWith(namespace) && iri.length > namespace.length);
    return found ? `${found.prefix}:${iri.slice(found.namespace.length)}` : iri;
  }

  /**
   * The full address of a predicate that the user has entered
   *
   * @param {string} text an address, or a short form with a known prefix, such as `cito:cites`
   * @returns {string}
   */
  expand(text) {
    const [prefix, name] = text.trim().split(/:(.*)/s);
    const found = this.#vocabularies.find(each => each.prefix === prefix);
    return found && name && !name.startsWith("//") ? found.namespace + name : text.trim();
  }
}
