/**
 * Starts and stops plugins and connects their annotated methods. Knows nothing about qooxdoo and about what the plugins do.
 *
 * @ignore(AbortController)
 * @typedef {object} Definition
 * @property {string} id
 * @property {Function} clazz class of the plugin. Its static field `state` contains the keys that the plugin owns
 * @property {(context: bibliograph.runtime.Context) => object} [create] creates the object, by default with
 *   `new clazz(context)`
 * @property {string[]} [requires] plugins that have to run, and start earlier
 * @property {string[]} [late] plugins that have to run, but may start later
 * @property {string[]} [optional] plugins that start earlier if there are any
 *
 * @typedef {{definition: Definition, scope: bibliograph.runtime.Scope, context: bibliograph.runtime.Context,
 *   object: object, annotations: Array<bibliograph.annotation.Annotation & {method: string}>}} Running
 */
@qx.decorator.Class({ name: "bibliograph.runtime.Manager" })
class Manager {
  /** @type {Map<string, Running>} in the order of their start */
  #running = new Map();

  /** @type {Map<string, Error>} plugins that could not start */
  #failed = new Map();

  /** @type {Map<bibliograph.runtime.Declaration, Array<{plugin: string, run: Function}>>} of actions and events */
  #handlers = new Map();

  /** @type {Map<bibliograph.runtime.Declaration, Array<{plugin: string, order: number}>>} */
  #contributions = new Map();

  /** @type {Map<bibliograph.runtime.Declaration, Set<Function>>} */
  #watchers = new Map();

  /** @type {Promise<void>} the latest update */
  #updating = Promise.resolve();

  #phases;
  #report;
  #createContext;

  /**
   * @param {object} options
   * @param {bibliograph.runtime.Store} options.store
   * @param {bibliograph.runtime.Declaration[]} options.phases in the order in which they run. After the first one, the
   *   contributions are collected and the observers are called
   * @param {(label: string, error: Error) => void} options.report receives errors, with the plugin and the method
   * @param {(definition: Definition, scope: bibliograph.runtime.Scope) => bibliograph.runtime.Context} options.createContext
   */
  constructor({ store, phases, report, createContext }) {
    this.store = store;
    this.#phases = phases;
    this.#report = report;
    this.#createContext =
      createContext ?? ((definition, scope) => new bibliograph.runtime.Context(this, definition, scope));
  }

  /** @returns {string[]} IDs of the running plugins */
  get running() {
    return [...this.#running.keys()];
  }

  /** @returns {ReadonlyMap<string, Error>} plugins that could not start, with the reason */
  get failed() {
    return this.#failed;
  }

  /**
   * Makes exactly these plugins run: stops those that are missing in the list and starts the new ones. Calls run one after
   * the other.
   *
   * @param {Definition[]} definitions
   * @returns {Promise<void>}
   */
  update(definitions) {
    this.#updating = this.#updating.then(() => this.#update(definitions));
    return this.#updating;
  }

  /**
   * Calls the handler of an action.
   *
   * @param {bibliograph.runtime.Declaration} action
   * @param {...unknown} args
   * @returns {Promise<unknown>}
   */
  async call(action, ...args) {
    const handlers = this.#handlers.get(action) ?? [];
    const { optional, first, timeout } = action.options;
    if (!handlers.length && !optional) {
      throw new Error(`No plugin handles the ${action}`);
    }
    const controller = new AbortController();
    const answer = async () => {
      for (const { run } of handlers) {
        const result = await run(args, controller.signal);
        if (!first || result !== undefined || controller.signal.aborted) {
          return result;
        }
      }
      return undefined;
    };
    if (!timeout) {
      return answer();
    }

    let timer;
    const expired = new Promise((_, reject) => {
      timer = setTimeout(() => {
        controller.abort();
        reject(new Error(`The ${action} took longer than ${timeout} ms`));
      }, timeout);
    });
    try {
      return await Promise.race([answer(), expired]);
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * Announces an event.
   *
   * @param {bibliograph.runtime.Declaration} event
   * @param {unknown} data
   */
  emit(event, data) {
    for (const { label, run } of [...(this.#handlers.get(event) ?? [])]) {
      this.#guard(label, () => run(data));
    }
  }

  /**
   * The contributions to an extension point, sorted by `order` (0 if it is missing), then in the order of the start.
   *
   * @param {bibliograph.runtime.Declaration} point
   * @returns {Array<{plugin: string, order: number} & Record<string, unknown>>}
   */
  collect(point) {
    return [...(this.#contributions.get(point) ?? [])].sort((a, b) => a.order - b.order);
  }

  /**
   * Calls a function with all contributions now and whenever they change.
   *
   * @param {bibliograph.runtime.Declaration} point
   * @param {(contributions: Array<{plugin: string, order: number} & Record<string, unknown>>) => void} listener
   * @returns {() => void} ends it
   */
  watch(point, listener) {
    if (!this.#watchers.has(point)) {
      this.#watchers.set(point, new Set());
    }
    this.#watchers.get(point).add(listener);
    listener(this.collect(point));
    return () => this.#watchers.get(point).delete(listener);
  }

  /**
   * @param {Definition[]} definitions
   * @returns {Promise<void>}
   */
  async #update(definitions) {
    this.#failed.clear();
    const order = Manager.#sort(definitions);
    const startable = () => {
      const ids = new Set(order.map(({ id }) => id).filter(id => !this.#failed.has(id)));
      const lacks = ({ id, requires = [], late = [] }) => ids.has(id) && [...requires, ...late].some(name => !ids.has(name));
      for (let missing; (missing = order.filter(lacks)).length;) {
        missing.forEach(({ id }) => ids.delete(id));
      }
      return ids;
    };

    await this.#stopAllExcept(startable());
    const started = [];
    for (const definition of order) {
      if (startable().has(definition.id) && !this.#running.has(definition.id)) {
        if (await this.#start(definition)) {
          started.push(definition.id);
        }
      }
    }
    // Failures and circular dependencies can take away what others need
    await this.#stopAllExcept(startable());
    for (const phase of this.#phases.slice(1)) {
      for (const id of started) {
        if (this.#running.has(id)) {
          if (!(await this.#runPhase(this.#running.get(id), phase))) {
            await this.#stopAllExcept(startable());
          }
        }
      }
    }
    for (const { id, requires = [], late = [] } of order) {
      if (!this.#running.has(id) && !this.#failed.has(id)) {
        const missing = [...requires, ...late].filter(name => !this.#running.has(name));
        this.#failed.set(id, new Error(`"${id}" needs ${missing.join(", ")}`));
      }
    }
  }

  /**
   * Connects a plugin and runs the first phase
   *
   * @param {Definition} definition
   * @returns {Promise<boolean>} whether it was successful
   */
  async #start(definition) {
    const { id, clazz: PluginClass } = definition;
    const scope = new bibliograph.runtime.Scope();
    const context = this.#createContext(definition, scope);
    /** @type {Running} */
    const plugin = { definition, scope, context, object: null, annotations: [] };
    this.#running.set(id, plugin);
    try {
      plugin.annotations = bibliograph.annotation.read(PluginClass);
      plugin.annotations.forEach(({ targets, sources }) => [...targets, ...sources].forEach(entry => context.check(entry)));
      plugin.object = definition.create ? definition.create(context) : new PluginClass(context);
      this.#connect(plugin);
    } catch (error) {
      await this.#fail(plugin, id, error);
      return false;
    }
    if (!(await this.#runPhase(plugin, this.#phases[0]))) {
      return false;
    }
    try {
      this.#contribute(plugin);
    } catch (error) {
      await this.#fail(plugin, id, error);
      return false;
    }
    for (const { method, kind, targets } of plugin.annotations) {
      if (kind === "observe") {
        const run = (...args) => plugin.object[method](...args);
        scope.add(this.store.observe({ label: `${id}.${method}`, from: targets, run }));
      }
    }
    return true;
  }

  /**
   * Adds the state and the handlers of a plugin
   *
   * @param {Running} plugin
   */
  #connect({ definition: { id, clazz }, scope, object, annotations }) {
    const keys = Object.values(clazz.state ?? {});
    const rules = annotations
      .filter(({ kind }) => kind === "computed" || kind === "loaded")
      .map(({ method, kind, targets, sources, options }) => ({
        label: `${id}.${method}`,
        kind,
        key: targets[0],
        from: sources,
        editable: Boolean(options.editable),
        run: (...args) => object[method](...args)
      }));
    scope.add(this.store.add(keys, rules));

    const owned = new Map(keys.map(key => [key.name, key]));
    for (const { method, kind, targets } of annotations) {
      const label = `${id}.${method}`;
      if (kind === "handles") {
        const [action] = targets;
        if (this.#handlers.get(action)?.length && !action.options.first) {
          throw new Error(`Both ${this.#handlers.get(action)[0].label} and ${label} handle the ${action}`);
        }
        this.#addHandler(scope, action, {
          label,
          run: (args, signal) => {
            const set = changes => {
              if (!scope.signal.aborted) {
                this.store.set(new Map(Object.entries(changes).map(([name, value]) => [Manager.#own(owned, name), value])));
              }
            };
            // Arguments that the caller has left out must not shift the last one
            const missing = Math.max(0, object[method].length - 1 - args.length);
            return object[method](...args, ...Array(missing).fill(undefined), { set, signal });
          }
        });
      } else if (kind === "on") {
        this.#addHandler(scope, targets[0], { label, run: data => object[method](data) });
      }
    }
  }

  /**
   * Collects the contributions of a plugin
   *
   * @param {Running} plugin
   */
  #contribute({ definition: { id }, scope, object, annotations }) {
    for (const { method, kind, targets } of annotations) {
      if (kind !== "contributes") {
        continue;
      }
      const [point] = targets;
      const contributions = object[method]();
      if (!Array.isArray(contributions)) {
        throw new TypeError(`${id}.${method} has to return an array`);
      }
      const added = contributions.map(contribution => ({ order: 0, ...contribution, plugin: id }));
      const change = update => {
        this.#contributions.set(point, update(this.#contributions.get(point) ?? []));
        for (const listener of [...(this.#watchers.get(point) ?? [])]) {
          listener(this.collect(point));
        }
      };
      scope.add(() => change(all => all.filter(contribution => !added.includes(contribution))));
      change(all => [...all, ...added]);
    }
  }

  /**
   * Runs the methods of a plugin for one phase
   *
   * @param {Running} plugin
   * @param {bibliograph.runtime.Declaration} phase
   * @returns {Promise<boolean>} whether they were successful. If not, the plugin is stopped
   */
  async #runPhase(plugin, phase) {
    for (const { method, kind, targets } of plugin.annotations) {
      if (kind === "phase" && targets[0] === phase) {
        try {
          await plugin.object[method]();
        } catch (error) {
          await this.#fail(plugin, `${plugin.definition.id}.${method}`, error);
          return false;
        }
      }
    }
    return true;
  }

  /**
   * @param {Running} plugin
   * @param {string} label
   * @param {Error} error
   * @returns {Promise<void>}
   */
  async #fail(plugin, label, error) {
    this.#report(label, error);
    this.#failed.set(plugin.definition.id, error);
    await this.#stop(plugin.definition.id);
  }

  /**
   * @param {Set<string>} ids
   * @returns {Promise<void>}
   */
  async #stopAllExcept(ids) {
    // Those that started last are the ones that need others
    for (const id of [...this.#running.keys()].reverse()) {
      if (!ids.has(id)) {
        await this.#stop(id);
      }
    }
  }

  /**
   * @param {string} id
   * @returns {Promise<void>}
   */
  async #stop(id) {
    const { scope, object } = this.#running.get(id);
    this.#running.delete(id);
    await scope.close(error => this.#report(id, error));
    object?.dispose?.();
  }

  /**
   * @param {bibliograph.runtime.Scope} scope
   * @param {bibliograph.runtime.Declaration} target
   * @param {{label: string, run: Function}} handler
   */
  #addHandler(scope, target, handler) {
    this.#handlers.set(target, [...(this.#handlers.get(target) ?? []), handler]);
    scope.add(() => {
      this.#handlers.set(
        target,
        this.#handlers.get(target).filter(other => other !== handler)
      );
    });
  }

  /**
   * Runs a function for which nobody waits
   *
   * @param {string} label
   * @param {() => unknown} run
   * @returns {Promise<void>}
   */
  async #guard(label, run) {
    try {
      await run();
    } catch (error) {
      this.#report(label, error);
    }
  }

  /**
   * @param {Map<string, bibliograph.runtime.Declaration>} owned keys of a plugin
   * @param {string} name
   * @returns {bibliograph.runtime.Declaration}
   */
  static #own(owned, name) {
    if (!owned.has(name)) {
      throw new TypeError(`The plugin has no state key "${name}"`);
    }
    return owned.get(name);
  }

  /**
   * Sorts plugins so that each comes after those that have to start earlier. The server has refused circular dependencies.
   *
   * @param {Definition[]} definitions
   * @returns {Definition[]}
   */
  static #sort(definitions) {
    const byId = new Map(definitions.map(definition => [definition.id, definition]));
    const sorted = new Set();
    const visited = new Set();
    const visit = definition => {
      if (definition && !visited.has(definition)) {
        visited.add(definition);
        [...(definition.requires ?? []), ...(definition.optional ?? [])].forEach(id => visit(byId.get(id)));
        sorted.add(definition);
      }
    };
    definitions.forEach(visit);
    return [...sorted];
  }
}
