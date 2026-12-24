/**
 * Holds the state, works out what follows from it, and tells observers.
 *
 * A change happens in one step: first the changed keys, then everything computed from them, then each affected observer is
 * called once. Observers cannot change the state. The class knows nothing about qooxdoo; a mirror, such as
 * {@link bibliograph.StateValue}, can make the values available for bindings.
 *
 * @ignore(AbortController)
 * @typedef {bibliograph.runtime.Declaration} Key
 * @typedef {{label: string, from: Key[], run: Function, controller?: AbortController}} Observer
 * @typedef {Observer & {kind: "computed"|"loaded", key: Key, editable: boolean}} Rule
 */
@qx.decorator.Class({ name: "bibliograph.runtime.Store" })
class Store {
  /** @type {Map<Key, unknown>} */
  #values = new Map();

  /** @type {Rule[]} in the order in which they have to run */
  #rules = [];

  /** @type {Set<Observer>} */
  #observers = new Set();

  /** @type {Set<Promise<void>>} what is running at the moment */
  #running = new Set();

  #notifying = false;

  #report;
  #check;
  #mirror;

  /**
   * @param {object} options
   * @param {(label: string, error: Error) => void} options.report receives the errors of observers and rules
   * @param {(key: Key, value: unknown) => boolean} [options.check] whether a value has the right type
   * @param {(changes: Map<Key, unknown>) => void} [options.mirror] receives all changes before the observers
   */
  constructor({ report, check = () => true, mirror = () => {} }) {
    this.#report = report;
    this.#check = check;
    this.#mirror = mirror;
  }

  /**
   * The value of a key
   *
   * @param {Key} key
   * @returns {unknown}
   */
  get(key) {
    if (!this.#values.has(key)) {
      throw new Error(`The ${key} is not available, because its plugin does not run`);
    }
    return this.#values.get(key);
  }

  /**
   * Whether there is a value for a key
   *
   * @param {Key} key
   * @returns {boolean}
   */
  has(key) {
    return this.#values.has(key);
  }

  /**
   * Adds the keys of a plugin and the rules for them.
   *
   * @param {Key[]} keys
   * @param {Rule[]} rules
   * @returns {() => void} removes them
   * @throws {Error} if two rules are for the same key, or if a value would follow from itself
   */
  add(keys, rules) {
    for (const key of keys) {
      this.#validate(key, key.options.init ?? null);
    }
    for (const rule of rules) {
      if (!keys.includes(rule.key)) {
        throw new Error(`${rule.label} sets the ${rule.key}, which belongs to another plugin`);
      }
    }
    const sorted = Store.#sort([...this.#rules, ...rules]);
    this.#rules = sorted;
    this.#commit(new Map(keys.map(key => [key, key.options.init ?? null])), new Set(rules));

    return () => {
      rules.forEach(rule => rule.controller?.abort());
      this.#rules = this.#rules.filter(rule => !rules.includes(rule));
      keys.forEach(key => this.#values.delete(key));
    };
  }

  /**
   * Adds an observer and calls it once with the current values.
   *
   * @param {Observer} observer
   * @returns {() => void} removes it
   */
  observe(observer) {
    this.#observers.add(observer);
    this.#call(observer);
    return () => {
      observer.controller?.abort();
      this.#observers.delete(observer);
    };
  }

  /**
   * Changes the state.
   *
   * @param {Map<Key, unknown>} changes
   * @throws {Error} if a value is of the wrong type or is computed, or if an observer tries to change the state
   */
  set(changes) {
    const different = new Map();
    for (const [key, value] of changes) {
      const rule = this.#rules.find(rule => rule.key === key);
      if (rule && !rule.editable) {
        throw new Error(`The ${key} follows from other keys and cannot be set`);
      }
      this.#validate(key, value);
      if (this.get(key) !== value) {
        different.set(key, value);
      }
    }
    if (!different.size) {
      return;
    }
    if (this.#notifying) {
      const names = [...different.keys()].map(key => key.id).join(", ");
      throw new Error(`Observers cannot change the state (${names}). Use a computed value or an action instead`);
    }
    this.#commit(different);
  }

  /**
   * Waits until no rule and no asynchronous observer is running. For tests.
   *
   * @returns {Promise<void>}
   */
  async settled() {
    while (this.#running.size) {
      await Promise.all(this.#running);
    }
  }

  /**
   * @param {Key} key
   * @param {unknown} value
   */
  #validate(key, value) {
    if (!this.#check(key, value)) {
      throw new TypeError(`The ${key} cannot have the value ${JSON.stringify(value)}`);
    }
  }

  /**
   * Changes the values, works out what follows, and tells the mirror and the observers
   *
   * @param {Map<Key, unknown>} changes
   * @param {Set<Rule>} [fresh] rules that have to run in any case
   */
  #commit(changes, fresh = new Set()) {
    const changed = new Set(changes.keys());
    changes.forEach((value, key) => this.#values.set(key, value));

    const loads = [];
    for (const rule of this.#rules) {
      const affected = fresh.has(rule) || rule.from.some(key => changed.has(key));
      if (!affected || (changes.has(rule.key) && !fresh.has(rule))) {
        continue;
      }
      const initial = rule.key.options.init ?? null;
      let value = initial;
      if (rule.kind === "loaded") {
        loads.push(rule);
      } else {
        try {
          value = rule.run(this.#snapshot(rule.from));
          this.#validate(rule.key, value);
        } catch (error) {
          this.#report(rule.label, error);
          value = initial;
        }
      }
      if (this.#values.get(rule.key) !== value) {
        this.#values.set(rule.key, value);
        changed.add(rule.key);
      }
    }

    this.#notifying = true;
    try {
      this.#mirror(new Map([...changed].map(key => [key, this.#values.get(key)])));
      for (const observer of [...this.#observers]) {
        if (observer.from.some(key => changed.has(key))) {
          this.#call(observer);
        }
      }
    } finally {
      this.#notifying = false;
    }
    loads.forEach(rule => this.#load(rule));
  }

  /**
   * Runs a rule that takes time
   *
   * @param {Rule} rule
   */
  #load(rule) {
    rule.controller?.abort();
    const { signal } = (rule.controller = new AbortController());
    this.#track(
      rule.label,
      signal,
      (async () => {
        const value = await rule.run(this.#snapshot(rule.from), { signal });
        if (!signal.aborted && this.get(rule.key) !== value) {
          this.#validate(rule.key, value);
          this.#commit(new Map([[rule.key, value]]));
        }
      })()
    );
  }

  /**
   * @param {Observer} observer
   */
  #call(observer) {
    observer.controller?.abort();
    const { signal } = (observer.controller = new AbortController());
    const notifying = this.#notifying;
    this.#notifying = true;
    try {
      const result = observer.run(this.#snapshot(observer.from), { signal });
      if (typeof result?.then === "function") {
        this.#track(observer.label, signal, result);
      }
    } catch (error) {
      this.#report(observer.label, error);
    } finally {
      this.#notifying = notifying;
    }
  }

  /**
   * Remembers a promise until it ends, and reports its error unless it was aborted
   *
   * @param {string} label
   * @param {AbortSignal} signal
   * @param {Promise<unknown>} promise
   */
  #track(label, signal, promise) {
    const running = Promise.resolve(promise)
      .catch(error => {
        if (!signal.aborted) {
          this.#report(label, error);
        }
      })
      .then(() => {
        this.#running.delete(running);
      });
    this.#running.add(running);
  }

  /**
   * @param {Key[]} keys
   * @returns {Readonly<Record<string, unknown>>} the values by the names of the keys
   */
  #snapshot(keys) {
    return Object.freeze(Object.fromEntries(keys.map(key => [key.name, this.get(key)])));
  }

  /**
   * Sorts rules so that each comes after those it depends on
   *
   * @param {Rule[]} rules
   * @returns {Rule[]}
   */
  static #sort(rules) {
    const byKey = new Map();
    for (const rule of rules) {
      if (byKey.has(rule.key)) {
        throw new Error(`Both ${byKey.get(rule.key).label} and ${rule.label} set the ${rule.key}`);
      }
      byKey.set(rule.key, rule);
    }
    const sorted = new Set();
    const visit = (rule, path) => {
      if (path.includes(rule)) {
        const names = [...path.slice(path.indexOf(rule)), rule].map(({ key }) => key.id);
        throw new Error(`Circular state: ${names.join(" → ")}`);
      }
      if (!sorted.has(rule)) {
        rule.from.filter(key => byKey.has(key)).forEach(key => visit(byKey.get(key), [...path, rule]));
        sorted.add(rule);
      }
    };
    rules.forEach(rule => visit(rule, []));
    return [...sorted];
  }
}
