/**
 * What the user has decided about merging, and what follows from it. It contains no widgets.
 *
 * The server does the same as is described here, see `comparing.py` and `merging.py`.
 *
 * @typedef {{library: string, library_name: string, key: string, version: number, label: string, type: string, folders: string[],
 *   tags: string[], notes: number, attachments: number, can_edit: boolean, can_relate: boolean}} Item
 * @typedef {{text: string, labels: Record<string, string>, persons: Array<{name: string, role: Record<string, string>}>,
 *   can_choose: boolean, same_as: number}} Value
 * @typedef {{id: string, name: string, labels: Record<string, string>, values: Value[], chosen: number,
 *   missing: Record<string, string[]>}} Row
 * @typedef {{items: Item[], rows: Row[], types: Record<string, string[]>}} Comparison
 * @typedef {{library: string, canEdit: boolean, trashed: number, folders: number, tags: number, notes: number, attachments: number,
 *   changes: number, takesOver: boolean, lost: Row[]}} Outcome
 */
@qx.define.Class()
class MergePlan extends qx.core.Object {
  /** @type {Comparison} */
  #comparison;

  /** @type {Map<string, number>} number of the item that remains, by library. Only for libraries that the user can change */
  #kept = new Map();

  /** @type {Set<string>} libraries whose items get the chosen values */
  #takesOver = new Set();

  /** @type {Map<string, number>} number of the item whose value was chosen, by the ID of the row */
  #choices = new Map();

  /**
   * @param {Comparison} comparison
   */
  constructor(comparison) {
    super();
    this.#comparison = comparison;
    comparison.items.forEach(({ library, can_edit: canEdit }, index) => {
      if (canEdit && !this.#kept.has(library)) {
        this.#kept.set(library, index);
        this.#takesOver.add(library);
      }
    });
    comparison.rows.forEach(({ id, chosen }) => this.#choices.set(id, chosen));
  }

  /** @returns {string[]} IDs of the libraries, that of the first item first */
  getLibraries() {
    return [...new Set(this.#comparison.items.map(({ library }) => library))];
  }

  /**
   * @param {number} index number of an item
   * @returns {boolean} whether it does not go to the trash
   */
  isKept(index) {
    const { library, can_edit: canEdit } = this.#comparison.items[index];
    return !canEdit || this.#kept.get(library) === index;
  }

  /**
   * @param {number} index number of the item that remains in its library
   */
  keep(index) {
    this.#kept.set(this.#comparison.items[index].library, index);
  }

  /**
   * @param {string} library
   * @returns {boolean} whether its item gets the chosen values
   */
  takesOver(library) {
    return this.#takesOver.has(library);
  }

  /**
   * @param {string} library
   * @param {boolean} takesOver
   */
  setTakesOver(library, takesOver) {
    this.#takesOver[takesOver ? "add" : "delete"](library);
  }

  /**
   * @param {string} row its ID
   * @param {number} index number of the item whose value is wanted
   */
  choose(row, index) {
    this.#choices.set(row, index);
  }

  /**
   * @param {Row} row
   * @param {number} index
   * @returns {boolean} whether an item has the chosen value
   */
  isChosen({ id, values }, index) {
    return values[index].can_choose && values[index].same_as === values[this.#choices.get(id)].same_as;
  }

  /** @returns {number} how many items remain, in all libraries */
  countRemaining() {
    return this.#comparison.items.filter((item, index) => this.isKept(index)).length;
  }

  /** @returns {string} key of the item that remains in the library of the first one */
  getKeptKey() {
    const { items } = this.#comparison;
    return items[this.#kept.get(items[0].library)].key;
  }

  /**
   * @param {string} library
   * @returns {Outcome} what happens to its items
   */
  describe(library) {
    const { items, rows } = this.#comparison;
    const own = items.map((item, index) => index).filter(index => items[index].library === library);
    const kept = this.#kept.get(library);
    if (kept === undefined) {
      return { library, canEdit: false, trashed: 0, folders: 0, tags: 0, notes: 0, attachments: 0, changes: 0, takesOver: false, lost: [] };
    }
    const others = own.filter(index => index !== kept);
    const added = name => new Set(others.flatMap(index => items[index][name]).filter(each => !items[kept][name].includes(each))).size;
    const sum = name => others.reduce((total, index) => total + items[index][name], 0);
    const type = this.#typeOf(library);
    const isEmpty = ({ text, persons }) => !text && !persons.length;
    let changes = 0;
    const lost = [];
    for (const row of rows) {
      const value = this.#valueOf(row, library, kept, others);
      if (!value || value.same_as === row.values[kept].same_as) {
        continue;
      }
      if (row.missing[library]?.includes(type) || (row.name === "type" && value.text !== type)) {
        lost.push(...(isEmpty(value) ? [] : [row]));
      } else {
        changes++;
      }
    }
    // The type can take away what the item has now
    if (type !== items[kept].type) {
      lost.push(...rows.filter(row => row.missing[library]?.includes(type) && !isEmpty(row.values[kept]) && !lost.includes(row)));
    }
    return {
      library,
      canEdit: true,
      trashed: others.length,
      folders: added("folders"),
      tags: added("tags"),
      notes: sum("notes"),
      attachments: sum("attachments"),
      changes,
      takesOver: this.takesOver(library),
      lost
    };
  }

  /**
   * @param {string} library
   * @returns {string} the type that its item gets
   */
  #typeOf(library) {
    const { items, rows, types } = this.#comparison;
    const row = rows.find(({ id }) => id === "type");
    const chosen = row?.values[this.#choices.get(row.id)].text;
    const own = items[this.#kept.get(library)].type;
    return chosen && this.takesOver(library) && types[library].includes(chosen) ? chosen : own;
  }

  /**
   * @param {Row} row
   * @param {string} library
   * @param {number} kept
   * @param {number[]} others the items that are merged into it
   * @returns {Value|undefined} what the item gets. Undefined if the row is about another library
   */
  #valueOf({ id, name, values }, library, kept, others) {
    if (!values[kept].can_choose) {
      return undefined;
    }
    const isOwn = id !== name;
    if (isOwn || this.takesOver(library)) {
      return values[this.#choices.get(id)];
    }
    // Only gaps are filled
    const filled = [kept, ...others].map(index => values[index]).find(({ text, persons }) => text || persons.length);
    return name === "type" ? values[kept] : (filled ?? values[kept]);
  }

  /** @returns {object} the body of the request */
  toRequest() {
    const { items } = this.#comparison;
    return {
      items: items.map(({ library, key, version }) => ({ library, key, version })),
      kept: Object.fromEntries([...this.#kept].map(([library, index]) => [library, items[index].key])),
      takes_over: [...this.#takesOver],
      choices: Object.fromEntries(this.#choices)
    };
  }
}
