/**
 * Something that plugins refer to in annotations and calls: a state key, extension point, action, event or phase.
 *
 * Declarations are created with {@link bibliograph.declare}. Since code refers to the object and not to its name, a typo
 * is found when the class is loaded.
 */
@qx.decorator.Class({ name: "bibliograph.runtime.Declaration" })
class Declaration {
  /**
   * @param {"state"|"point"|"action"|"event"|"phase"} kind
   * @param {string} owner ID of the plugin that declares it, or `core`
   * @param {string} name name within the owner
   * @param {Record<string, unknown>} options depend on the kind, see {@link bibliograph.declare}
   */
  constructor(kind, owner, name, options) {
    this.kind = kind;
    this.owner = owner;
    this.name = name;
    this.options = Object.freeze({ ...options });
    this.id = `${owner}.${name}`;
    Object.freeze(this);
  }

  /** @returns {string} */
  toString() {
    return `${this.kind} "${this.id}"`;
  }
}
