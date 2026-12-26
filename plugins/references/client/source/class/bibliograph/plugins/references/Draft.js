/**
 * Saves the changes of one item, and combines them with those of other users. Knows nothing about widgets.
 *
 * An item consists of parts: `type`, `creators`, `tags`, `statements`, `field:<name>` and `pid:<name>`. A change names the
 * part, its new value, and the value that the user has seen before. If somebody else has changed other parts in the meantime, both
 * changes are kept. Only if it was the same part, the user has to choose. Statements are always combined one by one.
 *
 * @typedef {{key: string, version: number, type: string, fields: Record<string, string>, pids: Record<string, string[]>,
 *   creators: Array<Record<string, string|string[]|null>>, tags: string[],
 *   statements?: bibliograph.plugins.references.Statements.Statement[]}} Item
 * @typedef {{status: "saved"|"conflict"|"missing"|"invalid"|"refused", current: Item|null, message: string}} Result
 */
@qx.decorator.Class()
class Draft {
  /** @type {Item} */
  #item;

  /** @type {Promise<unknown>} */
  #last = Promise.resolve();

  #send;
  #choose;

  /**
   * @param {object} options
   * @param {Item} options.item
   * @param {(change: Record<string, unknown>) => Promise<Result>} options.send saves an `ItemChange` of the server
   * @param {(part: string, mine: unknown, theirs: unknown) => Promise<"mine"|"theirs">} options.choose asks the user
   */
  constructor({ item, send, choose }) {
    this.#item = item;
    this.#send = send;
    this.#choose = choose;
  }

  /** @returns {Item} the latest state that is known */
  get item() {
    return this.#item;
  }

  /**
   * Accepts a state that was loaded, unless it is older than the one that is known. With the same version, the names of
   * linked entries can still be others, because renaming an entry does not change the items.
   *
   * @param {Item} item
   * @returns {boolean} whether it was accepted
   */
  update(item) {
    if (item.version < this.#item.version) {
      return false;
    }
    this.#item = item;
    return true;
  }

  /**
   * Saves changes, after those that are still being saved.
   *
   * @param {Record<string, {from: unknown, to: unknown}>} parts
   * @returns {Promise<void>} afterwards, `item` contains the result
   * @throws {Error} if the changes were not saved
   */
  change(parts) {
    const result = this.#last.then(() => this.#save(parts));
    this.#last = result.catch(() => {});
    return result;
  }

  /**
   * The value of a part. Two values are equal if their JSON is.
   *
   * @param {Item} item
   * @param {string} part
   * @returns {unknown}
   */
  static part(item, part) {
    const [kind, name] = part.split(":");
    switch (kind) {
      case "field":
        return item.fields[name] ?? "";
      case "pid":
        return item.pids[name] ?? [];
      case "creators":
        return item.creators.map(({ role, family, given, pids }) => ({ role, family, given: given ?? null, pids: pids ?? [] }));
      case "statements":
        return item.statements ?? [];
      default:
        return item[kind];
    }
  }

  /**
   * Whether two values of a part are equal
   *
   * @param {unknown} a
   * @param {unknown} b
   * @returns {boolean}
   */
  static equal(a, b) {
    return JSON.stringify(a) === JSON.stringify(b);
  }

  /**
   * The parts in which two states of an item differ
   *
   * @param {Item} before
   * @param {Item} after
   * @returns {Record<string, {from: unknown, to: unknown}>}
   */
  static difference(before, after) {
    const names = kind => Object.keys({ ...before[kind], ...after[kind] });
    const parts = ["type", "creators", "tags", ...names("fields").map(name => `field:${name}`), ...names("pids").map(name => `pid:${name}`)];
    const changes = parts.map(part => [part, { from: Draft.part(before, part), to: Draft.part(after, part) }]);
    return Object.fromEntries(changes.filter(([, { from, to }]) => !Draft.equal(from, to)));
  }

  /**
   * @param {Record<string, {from: unknown, to: unknown}>} parts
   * @returns {Promise<void>}
   */
  async #save(parts) {
    const seen = new Map(Object.entries(parts).map(([part, { from }]) => [part, from]));
    const wanted = new Map(Object.entries(parts).map(([part, { to }]) => [part, to]));
    for (;;) {
      for (const [part, mine] of [...wanted]) {
        if (part === "statements") {
          const present = Draft.part(this.#item, part);
          wanted.set(part, bibliograph.plugins.references.Statements.merge(seen.get(part), mine, present));
          seen.set(part, present);
          continue;
        }
        // The state can change again while the user is thinking
        let theirs = Draft.part(this.#item, part);
        while (!Draft.equal(theirs, seen.get(part)) && !Draft.equal(theirs, mine)) {
          if ((await this.#choose(part, mine, theirs)) === "theirs") {
            wanted.delete(part);
            break;
          }
          seen.set(part, theirs);
          theirs = Draft.part(this.#item, part);
        }
      }
      if (!wanted.size) {
        return;
      }
      const { status, current, message } = await this.#send(Draft.#toChange(this.#item, wanted));
      if (current) {
        this.update(current);
      }
      if (status === "saved") {
        return;
      }
      if (status !== "conflict") {
        throw new Error(message);
      }
    }
  }

  /**
   * @param {Item} item
   * @param {Map<string, unknown>} parts
   * @returns {Record<string, unknown>}
   */
  static #toChange({ key, version }, parts) {
    const change = { key, version };
    for (const [part, value] of parts) {
      const [kind, name] = part.split(":");
      if (name) {
        change[`${kind}s`] ??= {};
        change[`${kind}s`][name] = value;
      } else {
        change[kind] = value;
      }
    }
    return change;
  }
}
