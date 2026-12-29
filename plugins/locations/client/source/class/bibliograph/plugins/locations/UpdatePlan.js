/**
 * What the user has decided about updating copies, and what follows from it. It contains no widgets.
 *
 * The rules for the suggestions are on the server, see `deciding.py`.
 *
 * @typedef {{library: string, library_name: string, key: string, version: number, label: string, can_edit: boolean}} Copy
 * @typedef {"linked"|"newest"|"removed"|"missing"|"complete"|"changed_twice"|"other_entries"|"different"} Reason
 * @typedef {{id: string, name: string, labels: Record<string, string>, values: Array<bibliograph.plugins.references.ComparisonTable.Value
 *   & {same_as: number, exists: boolean}>, changes: number[][], suggested: number|null, reason: Reason, newer: number|null}} Row
 *   `changes` has for each copy the numbers of the copies that change if its value is chosen
 * @typedef {{items: Copy[], rows: Row[]}} Copies
 */
@qx.define.Class()
class UpdatePlan extends qx.core.Object {
  /** @type {Copies} */
  #copies;

  /** @type {Map<string, number>} number of the copy whose value was chosen, by the ID of the row */
  #choices = new Map();

  /** @type {Set<string>} IDs of the rows in which the copies shall stay different */
  #left = new Set();

  /** @type {Set<number>} numbers of the copies to change */
  #updated = new Set();

  /**
   * @param {Copies} copies
   */
  constructor(copies) {
    super();
    this.#copies = copies;
    copies.items.forEach(({ can_edit: canEdit }, index) => canEdit && this.#updated.add(index));
    copies.rows.forEach(({ id, suggested }) => suggested !== null && this.#choices.set(id, suggested));
  }

  /**
   * @param {string} row its ID
   * @param {number} index number of the copy with the right value
   */
  choose(row, index) {
    this.#left.delete(row);
    this.#choices.set(row, index);
  }

  /**
   * Chooses all values that a copy has. Empty ones are left out, so that nothing is lost
   *
   * @param {number} index
   */
  chooseAll(index) {
    for (const { id, values } of this.#copies.rows) {
      const { can_choose: canChoose, text, persons } = values[index];
      if (canChoose && (text || persons.length)) {
        this.choose(id, index);
      }
    }
  }

  /**
   * @param {string} row its ID
   * @param {boolean} isLeft whether the copies shall stay different here
   */
  setLeft(row, isLeft) {
    this.#left[isLeft ? "add" : "delete"](row);
  }

  /**
   * @param {string} row its ID
   * @returns {boolean}
   */
  isLeft(row) {
    return this.#left.has(row);
  }

  /**
   * @param {number} index number of a copy
   * @param {boolean} isUpdated
   */
  setUpdated(index, isUpdated) {
    this.#updated[isUpdated ? "add" : "delete"](index);
  }

  /**
   * @param {number} index
   * @returns {boolean} whether the user wants to change this copy
   */
  isUpdated(index) {
    return this.#updated.has(index);
  }

  /**
   * @param {Row} row
   * @param {number} index
   * @returns {boolean} whether a copy has the chosen value
   */
  isChosen({ id, values }, index) {
    const chosen = this.#chosen(id);
    return chosen !== undefined && values[index].same_as === values[chosen].same_as;
  }

  /**
   * @param {Row} row
   * @returns {"left"|"own"|Reason} why this value is chosen, or none
   */
  reasonFor(row) {
    if (this.isLeft(row.id)) {
      return "left";
    }
    const chosen = this.#chosen(row.id);
    const isOwn = chosen !== undefined && (row.suggested === null || !this.isChosen(row, row.suggested));
    return isOwn ? "own" : row.reason;
  }

  /**
   * @param {number} index number of a copy
   * @returns {Row[]} the rows in which it does not have the chosen value
   */
  outdatedRows(index) {
    return this.#copies.rows.filter(({ id, changes }) => changes[this.#chosen(id)]?.includes(index));
  }

  /** @returns {number} how many copies change */
  countChanged() {
    return [...this.#updated].filter(index => this.outdatedRows(index).length > 0).length;
  }

  /** @returns {boolean} whether there is anything to do */
  hasChanges() {
    return this.countChanged() > 0 || this.#left.size > 0;
  }

  /** @returns {object} the body of the request */
  toRequest() {
    return {
      items: this.#copies.items.map(({ library, key, version }) => ({ library, key, version })),
      update: [...this.#updated],
      choices: Object.fromEntries([...this.#choices].filter(([id]) => !this.#left.has(id))),
      left: [...this.#left]
    };
  }

  /**
   * @param {string} row its ID
   * @returns {number|undefined}
   */
  #chosen(row) {
    return this.#left.has(row) ? undefined : this.#choices.get(row);
  }
}
