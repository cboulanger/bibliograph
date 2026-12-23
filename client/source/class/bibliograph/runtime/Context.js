/**
 * What a plugin receives in its constructor: its only access to the application. Everything that is added through it
 * disappears when the plugin stops.
 */
@qx.decorator.Class({ name: "bibliograph.runtime.Context" })
class Context {
  /** @type {bibliograph.runtime.Manager} */
  #manager;

  /** @type {string[]} the plugins whose declarations may be used */
  #known;

  /**
   * @param {bibliograph.runtime.Manager} manager
   * @param {bibliograph.runtime.Manager.Definition} definition the plugin
   * @param {bibliograph.runtime.Scope} scope
   */
  constructor(manager, definition, scope) {
    this.#manager = manager;
    this.#known = [
      "core",
      bibliograph.runtime.Context.owner(definition.id),
      ...(definition.requires ?? []),
      ...(definition.late ?? [])
    ];
    /** @type {string} ID of the plugin */
    this.id = definition.id;
    /** @type {bibliograph.runtime.Scope} */
    this.scope = scope;
  }

  /**
   * The plugin that an ID belongs to. Extensions have the ID of their plugin, a slash and their name.
   *
   * @param {string} id
   * @returns {string}
   */
  static owner(id) {
    return id.split("/")[0];
  }

  /** @returns {AbortSignal} fires when the plugin stops */
  get signal() {
    return this.scope.signal;
  }

  /**
   * The current value of a state key. Prefer annotations, which also tell about changes.
   *
   * @param {bibliograph.runtime.Declaration} key
   * @returns {unknown}
   */
  get(key) {
    return this.#manager.store.get(this.check(key));
  }

  /**
   * Calls an action.
   *
   * @param {bibliograph.runtime.Declaration} action
   * @param {...unknown} args
   * @returns {Promise<unknown>} the result of the handler
   */
  async call(action, ...args) {
    return this.#manager.call(this.check(action), ...args);
  }

  /**
   * Announces an event. Nobody waits for the handlers.
   *
   * @param {bibliograph.runtime.Declaration} event
   * @param {unknown} [data]
   */
  emit(event, data) {
    this.#manager.emit(this.check(event), data);
  }

  /**
   * The contributions of all plugins to an extension point.
   *
   * @param {bibliograph.runtime.Declaration} point
   * @returns {Array<{plugin: string} & Record<string, unknown>>}
   */
  collect(point) {
    return this.#manager.collect(this.check(point));
  }

  /**
   * Calls a function with all contributions now and whenever they change.
   *
   * @param {bibliograph.runtime.Declaration} point
   * @param {(contributions: Array<{plugin: string} & Record<string, unknown>>) => void} listener
   */
  watch(point, listener) {
    this.scope.add(this.#manager.watch(this.check(point), listener));
  }

  /**
   * Calls a function when the plugin stops.
   *
   * @param {() => unknown} undo
   */
  onStop(undo) {
    this.scope.add(undo);
  }

  /**
   * Makes sure that the plugin may use a declaration
   *
   * @param {bibliograph.runtime.Declaration} declaration
   * @returns {bibliograph.runtime.Declaration} the same
   * @throws {Error} if it belongs to a plugin that is not a dependency
   */
  check(declaration) {
    if (!declaration) {
      throw new TypeError("This needs a declared object. Is there a typo in its name?");
    }
    if (!this.#known.includes(declaration.owner)) {
      throw new Error(`"${this.id}" uses the ${declaration}, but does not require "${declaration.owner}"`);
    }
    return declaration;
  }
}
