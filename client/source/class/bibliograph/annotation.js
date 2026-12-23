/**
 * Annotations that connect the methods of a plugin to the application. Method names have no meaning.
 *
 * Compiled code uses them as decorators:
 *
 * <pre class='javascript'>
 * &#64;bibliograph.annotation.observe(bibliograph.api.state.user)
 * showUser({ user }) { … }
 * </pre>
 *
 * Extensions are not compiled, and browsers do not support decorators yet. They write the same in a table, in which a
 * method can also have an array of annotations:
 *
 * <pre class='javascript'>
 * static annotations = { showUser: bibliograph.annotation.observe(bibliograph.api.state.user) };
 * </pre>
 *
 * @typedef {{kind: string, targets: bibliograph.runtime.Declaration[], sources: bibliograph.runtime.Declaration[],
 *   options: Record<string, unknown>}} Annotation
 */
@qx.decorator.Class({ name: "bibliograph.annotation", type: "static" })
class annotation {
  static {
    // Where the compiled decorators keep the annotations of a class. No browser defines it yet
    Symbol.metadata ??= Symbol.for("Symbol.metadata");
  }

  /** Key of the annotations in the metadata of a class */
  static #KEY = Symbol("bibliograph.annotations");

  /**
   * The method runs in a phase of the start. It may be asynchronous; plugins that need this one wait for it.
   *
   * @param {bibliograph.runtime.Declaration} phase one of `bibliograph.api.phases`
   * @returns {Function & Annotation}
   */
  static phase(phase) {
    return annotation.#create("phase", "phase", [phase]);
  }

  /**
   * The method updates the interface when one of the keys has changed, and once at the start. It receives an object with
   * the values of the keys, and an object with an abort signal that fires when it is called again. It cannot change the
   * state.
   *
   * @param {...bibliograph.runtime.Declaration} keys
   * @returns {Function & Annotation}
   */
  static observe(...keys) {
    return annotation.#create("observe", "state", keys);
  }

  /**
   * The method returns the value of a key that follows from other keys. It receives an object with their values.
   *
   * @param {bibliograph.runtime.Declaration} key a key of the plugin itself
   * @param {bibliograph.runtime.Declaration[]} sources the keys it follows from
   * @param {{editable?: boolean}} [options] with `editable`, actions can set the key too, until a source changes
   * @returns {Function & Annotation}
   */
  static computed(key, sources, options = {}) {
    return annotation.#create("computed", "state", [key], sources, options);
  }

  /**
   * Like {@link #computed} for values that take time, such as answers of the server. Meanwhile, the key has its initial
   * value. The method receives an abort signal as the second argument, in an object. If a source changes again, the signal
   * fires and the result is ignored.
   *
   * @param {bibliograph.runtime.Declaration} key a key of the plugin itself
   * @param {bibliograph.runtime.Declaration[]} sources the keys it follows from
   * @returns {Function & Annotation}
   */
  static loaded(key, sources) {
    return annotation.#create("loaded", "state", [key], sources);
  }

  /**
   * The method carries out an action. It receives the arguments of the call, followed by an object with `set(changes)`,
   * which changes the state of the plugin, and `signal`, which fires after the timeout of the action.
   *
   * @param {bibliograph.runtime.Declaration} action
   * @returns {Function & Annotation}
   */
  static handles(action) {
    return annotation.#create("handles", "action", [action]);
  }

  /**
   * The method returns contributions to an extension point, as an array. It runs once, when the plugin starts. What a
   * contribution looks like is documented with the point.
   *
   * @param {bibliograph.runtime.Declaration} point
   * @returns {Function & Annotation}
   */
  static contributes(point) {
    return annotation.#create("contributes", "point", [point]);
  }

  /**
   * The method handles an event. It receives the data of the event.
   *
   * @param {bibliograph.runtime.Declaration} event
   * @returns {Function & Annotation}
   */
  static on(event) {
    return annotation.#create("on", "event", [event]);
  }

  /**
   * All annotations of a class, those of its superclasses first. A subclass that overrides a method keeps the annotations
   * of the method, unless it writes its own.
   *
   * @param {Function} clazz
   * @returns {Array<Annotation & {method: string}>}
   * @throws {TypeError} if the table names a method that does not exist
   */
  static read(clazz) {
    const methods = new Map();
    const chain = [];
    for (let current = clazz; current && current !== Function.prototype; current = Object.getPrototypeOf(current)) {
      chain.unshift(current);
    }
    for (const current of chain) {
      const metadata = Object.hasOwn(current, Symbol.metadata) ? current[Symbol.metadata] : null;
      if (metadata && Object.hasOwn(metadata, annotation.#KEY)) {
        metadata[annotation.#KEY].forEach((annotations, method) => methods.set(method, annotations));
      }
      if (Object.hasOwn(current, "annotations")) {
        for (const [method, annotations] of Object.entries(current.annotations)) {
          methods.set(method, [annotations].flat());
        }
      }
    }

    const result = [];
    for (const [method, annotations] of methods) {
      if (typeof clazz.prototype[method] !== "function") {
        throw new TypeError(`There is no method "${method}" for the annotation`);
      }
      for (const { kind, targets, sources, options } of annotations) {
        if (!kind) {
          throw new TypeError(`The table entry "${method}" is not an annotation`);
        }
        result.push({ method, kind, targets, sources, options });
      }
    }
    return result;
  }

  /**
   * Creates a function that works as a decorator and carries the same information for a table
   *
   * @param {string} kind
   * @param {string} expected kind of the declarations
   * @param {bibliograph.runtime.Declaration[]} targets
   * @param {bibliograph.runtime.Declaration[]} [sources]
   * @param {Record<string, unknown>} [options]
   * @returns {Function & Annotation}
   */
  static #create(kind, expected, targets, sources = [], options = {}) {
    if (!targets.length || [...targets, ...sources].some(declaration => declaration?.kind !== expected)) {
      throw new TypeError(`"${kind}" needs a declared ${expected}. Is there a typo in its name?`);
    }
    const names = (sources.length ? sources : targets).map(declaration => declaration.name);
    if (new Set(names).size < names.length) {
      throw new TypeError(`"${kind}" cannot use two keys with the same name`);
    }

    const decorate = (method, context) => {
      if (context.kind !== "method" || context.static || context.private) {
        throw new TypeError(`"${kind}" is for public methods, not for "${String(context.name)}"`);
      }
      if (!Object.hasOwn(context.metadata, annotation.#KEY)) {
        context.metadata[annotation.#KEY] = new Map();
      }
      const methods = context.metadata[annotation.#KEY];
      // Decorators run from bottom to top, but should apply in the order of the source
      methods.set(context.name, [decorate, ...(methods.get(context.name) ?? [])]);
    };
    return Object.assign(decorate, { kind, targets, sources, options });
  }
}
