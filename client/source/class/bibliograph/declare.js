/**
 * Creates the declarations of the core or of a plugin, usually in its class `api`:
 *
 * <pre class='javascript'>
 * static state = bibliograph.declare.state("sample", { notes: { check: "Array", init: [] } });
 * </pre>
 *
 * Each method returns an object with one {@link bibliograph.runtime.Declaration} for each name.
 *
 * @require(bibliograph.runtime.Declaration)
 */
@qx.decorator.Class({ name: "bibliograph.declare", type: "static" })
class declare {
  /**
   * @type {Map<string, bibliograph.runtime.Declaration>} events that the server sends, by their names there
   */
  static #serverEvents = new Map();

  /**
   * State keys. Only actions of the owner can change them.
   *
   * @param {string} owner ID of the plugin, or `core`
   * @param {Record<string, {check: string|string[]|Function, init?: unknown, nullable?: boolean}>} keys type and initial
   *   value of each key, as in a qooxdoo property. Without `init`, the value is `null` at first
   * @returns {Record<string, bibliograph.runtime.Declaration>}
   */
  static state(owner, keys) {
    return declare.#all("state", owner, keys);
  }

  /**
   * Extension points: parts of the interface that several plugins can add to.
   *
   * @param {string} owner ID of the plugin, or `core`
   * @param {string[]} names
   * @returns {Record<string, bibliograph.runtime.Declaration>}
   */
  static points(owner, names) {
    return declare.#all("point", owner, Object.fromEntries(names.map(name => [name, {}])));
  }

  /**
   * Actions: things that one plugin does on request.
   *
   * @param {string} owner ID of the plugin, or `core`
   * @param {Record<string, {optional?: boolean, first?: boolean, timeout?: number}>} actions with `optional`, a call
   *   without a handler returns `undefined` instead of failing. With `first`, several plugins may handle the action, and
   *   the first result that is not `undefined` counts. `timeout` is in milliseconds
   * @returns {Record<string, bibliograph.runtime.Declaration>}
   */
  static actions(owner, actions) {
    return declare.#all("action", owner, actions);
  }

  /**
   * Events: something that has happened.
   *
   * @param {string} owner ID of the plugin, or `core`
   * @param {Record<string, {server?: string}>} events `server` is the name of the event on the server, if it comes from
   *   there
   * @returns {Record<string, bibliograph.runtime.Declaration>}
   */
  static events(owner, events) {
    const declarations = declare.#all("event", owner, events);
    for (const declaration of Object.values(declarations)) {
      if (declaration.options.server) {
        declare.#serverEvents.set(declaration.options.server, declaration);
      }
    }
    return declarations;
  }

  /**
   * Startup phases, which only the core declares.
   *
   * @param {string[]} names in the order in which they run
   * @returns {Record<string, bibliograph.runtime.Declaration>}
   */
  static phases(names) {
    return declare.#all("phase", "core", Object.fromEntries(names.map(name => [name, {}])));
  }

  /**
   * The event that stands for an event of the server
   *
   * @param {string} name name on the server
   * @returns {bibliograph.runtime.Declaration|undefined} undefined if no part of the client knows it
   */
  static serverEvent(name) {
    return declare.#serverEvents.get(name);
  }

  /**
   * @param {string} kind
   * @param {string} owner
   * @param {Record<string, Record<string, unknown>>} entries
   * @returns {Record<string, bibliograph.runtime.Declaration>}
   */
  static #all(kind, owner, entries) {
    const create = ([name, options]) => [name, new bibliograph.runtime.Declaration(kind, owner, name, options)];
    return Object.freeze(Object.fromEntries(Object.entries(entries).map(create)));
  }
}
