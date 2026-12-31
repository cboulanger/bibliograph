/**
 * The parts of the address: what the plugins contribute, together with what the server says about them.
 *
 * @typedef {{id: string, needs: string[], enabled: boolean}} Description
 * @typedef {(value: string|null, options: {signal: AbortSignal, values: Record<string, string>}) => unknown} Open
 * @typedef {{id: string, part: bibliograph.AddressPart, open: Open}} Contribution
 */
@qx.define.Class()
class Parts extends qx.core.Object {
  /** @type {Map<string, Description>} */
  #descriptions;

  /** @type {Contribution[]} in the order of the address */
  #contributions = [];

  /**
   * @param {Contribution[]} contributions by their `order`
   * @param {Description[]} descriptions
   * @param {(message: string) => void} report tells developers about mistakes. The contribution is left out then
   */
  constructor(contributions, descriptions, report) {
    super();
    this.#descriptions = new Map(descriptions.map(description => [description.id, description]));
    const ids = new Set();
    for (const contribution of contributions) {
      const { id } = contribution;
      if (ids.has(id)) {
        report(`There is already a part "${id}" of the address`);
      } else if (!this.#descriptions.has(id)) {
        report(`The server does not know the part "${id}" of the address`);
      } else {
        ids.add(id);
        this.#contributions.push(contribution);
      }
    }
  }

  /** @returns {Set<string>} IDs of all parts, also those that are switched off */
  getIds() {
    return new Set(this.#contributions.map(({ id }) => id));
  }

  /** @returns {Map<string, string>} what the user sees now. A part is missing if one that it needs is missing */
  getValues() {
    const values = new Map();
    for (const { id, part } of this.#getEnabled()) {
      if (part.getValue() && this.#needs(id).every(needed => values.has(needed))) {
        values.set(id, part.getValue());
      }
    }
    return values;
  }

  /**
   * @param {Map<string, string>} link
   * @returns {boolean} whether it is about any of the parts that are switched on
   */
  concerns(link) {
    return this.#getEnabled().some(({ id }) => link.has(id));
  }

  /**
   * Shows what a link is about, one part after the other. Parts that the link does not name return to their default
   *
   * @param {Map<string, string>} link
   * @param {AbortSignal} signal ends it
   * @returns {Promise<string[]>} messages for the user about what could not be shown
   */
  async open(link, signal) {
    const enabled = this.#getEnabled();
    const values = Object.freeze(Object.fromEntries(enabled.filter(({ id }) => link.has(id)).map(({ id }) => [id, link.get(id)])));
    const failed = new Set();
    const problems = [];
    for (const { id, open } of enabled) {
      if (this.#needs(id).some(needed => failed.has(needed))) {
        failed.add(id);
        continue;
      }
      try {
        await open(values[id] ?? null, { signal, values });
      } catch (error) {
        if (!signal.aborted) {
          failed.add(id);
          problems.push(error.message);
        }
      }
      if (signal.aborted) {
        return [];
      }
    }
    return problems;
  }

  /** @returns {Contribution[]} */
  #getEnabled() {
    return this.#contributions.filter(({ id }) => this.#descriptions.get(id).enabled);
  }

  /**
   * @param {string} id
   * @returns {string[]}
   */
  #needs(id) {
    return this.#descriptions.get(id).needs;
  }
}
