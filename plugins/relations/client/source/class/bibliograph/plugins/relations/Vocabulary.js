/**
 * The labels of predicates. Knows nothing about widgets.
 *
 * @typedef {{iri: string, labels: Record<string, string>, inverse: Record<string, string>, expects: "item"|"iri"|"text",
 *   qualifies?: boolean, is_date?: boolean}} Term
 * @typedef {{prefix: string, namespace: string, label: string, acronym: string, terms: Term[]}} VocabularyData
 * @typedef {{iri: string, label: string, short: string, acronym: string, names: string, expects: string, isDate: boolean}} OfferedTerm
 *   `names` has everything by which users can find it, in lower case, with a space before each word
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

  /** @returns {OfferedTerm[]} all predicates that are offered */
  terms() {
    return this.#offered(false);
  }

  /** @returns {OfferedTerm[]} predicates that say something about a relation */
  qualifiers() {
    return this.#offered(true);
  }

  /**
   * @param {boolean} qualifies
   * @returns {OfferedTerm[]}
   */
  #offered(qualifies) {
    return this.#all()
      .filter(term => Boolean(term.qualifies) === qualifies)
      .map(({ iri, labels, expects }) => {
        const [short, acronym] = [this.short(iri), this.acronym(iri)];
        const names = ` ${[...Object.values(labels), short, short.split(":").at(-1), acronym].join(" ")}`.toLowerCase();
        return { iri, label: this.label(iri), short, acronym, names, expects, isDate: this.isDate(iri) };
      });
  }

  /**
   * Those predicates with words that begin like all words of a text, in their name in any language or in that of the vocabulary
   *
   * @param {OfferedTerm[]} terms
   * @param {string} text
   * @returns {OfferedTerm[]} those whose label begins with the text come first
   */
  static find(terms, text) {
    const wanted = text.trim().toLowerCase();
    const words = wanted.split(/\s/).filter(Boolean);
    const found = terms.filter(({ names }) => words.every(word => names.includes(` ${word}`)));
    const isFirst = ({ label }) => label.toLowerCase().startsWith(wanted);
    return [...found.filter(isFirst), ...found.filter(term => !isFirst(term))];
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
   * @returns {VocabularyData|undefined} the vocabulary to which a predicate belongs
   */
  #vocabularyOf(iri) {
    return this.#vocabularies.find(({ namespace }) => iri.startsWith(namespace) && iri.length > namespace.length);
  }

  /**
   * @param {string} iri
   * @returns {string} the short name of the vocabulary, for example `CiTO`, or an empty text if it is not known
   */
  acronym(iri) {
    const found = this.#vocabularyOf(iri);
    return found ? found.acronym || found.prefix : "";
  }

  /**
   * @param {string} iri
   * @returns {string} for example `cito:cites`, or the address itself if no vocabulary has this namespace
   */
  short(iri) {
    const found = this.#vocabularyOf(iri);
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
