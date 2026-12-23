/** Unit tests of {@link bibliograph.runtime.Manager} */
@qx.decorator.Class({ name: "bibliograph.test.runtime.Manager" })
class ManagerTest extends qx.dev.unit.TestCase {
  static phases = bibliograph.declare.phases(["first", "second"]);
  static points = bibliograph.declare.points("core", ["bar"]);
  static events = bibliograph.declare.events("core", { happened: {} });
  static actions = bibliograph.declare.actions("core", {
    run: {},
    maybe: { optional: true },
    ask: { first: true },
    slow: { timeout: 20 }
  });

  /** Creates a manager without plugins */
  setUp() {
    this.log = [];
    this.errors = [];
    const report = (label, error) => this.errors.push(`${label}: ${error.message}`);
    this.store = new bibliograph.runtime.Store({ report });
    this.manager = new bibliograph.runtime.Manager({
      store: this.store,
      phases: Object.values(bibliograph.test.runtime.Manager.phases),
      report
    });
  }

  /**
   * Creates the definition of a plugin
   *
   * @param {string} id
   * @param {Record<string, Function>} methods
   * @param {Record<string, bibliograph.annotation.Annotation>} annotations
   * @param {Partial<bibliograph.runtime.Manager.Definition>} [more]
   * @returns {bibliograph.runtime.Manager.Definition}
   */
  define(id, methods, annotations, more = {}) {
    const { state } = more;
    class Test {
      static annotations = annotations;
      static state = state;

      /** @param {bibliograph.runtime.Context} context */
      constructor(context) {
        this.context = context;
      }
    }
    Object.assign(Test.prototype, methods);
    return { ...more, id, clazz: Test };
  }

  /**
   * A plugin that writes to the log when it starts and stops
   *
   * @param {string} id
   * @param {Partial<bibliograph.runtime.Manager.Definition>} [more]
   * @returns {bibliograph.runtime.Manager.Definition}
   */
  logging(id, more) {
    const { log } = this;
    const { phase } = bibliograph.annotation;
    const { first, second } = bibliograph.test.runtime.Manager.phases;
    const methods = {
      begin() {
        log.push(`${id} first`);
        this.context.onStop(() => log.push(`${id} stopped`));
      },
      go: () => log.push(`${id} second`)
    };
    return this.define(id, methods, { begin: phase(first), go: phase(second) }, more);
  }

  async "test order of start and stop"() {
    const a = this.logging("a", { requires: ["b"] });
    const b = this.logging("b", { optional: ["c", "missing"] });
    const c = this.logging("c");
    await this.manager.update([a, b, c]);
    this.assertArrayEquals(["c first", "b first", "a first", "c second", "b second", "a second"], this.log.splice(0));

    // One that joins later runs all phases
    await this.manager.update([a, b, c, this.logging("d")]);
    this.assertArrayEquals(["d first", "d second"], this.log.splice(0));

    await this.manager.update([a, c]);
    this.assertArrayEquals(["d stopped", "a stopped", "b stopped"], this.log.splice(0));
    this.assertArrayEquals(["c"], this.manager.running);
    this.assertMatch(this.manager.failed.get("a").message, /needs b/);
  }

  async "test a failure stops the plugin and its dependents only"() {
    const { phase } = bibliograph.annotation;
    const { first, second } = bibliograph.test.runtime.Manager.phases;
    const fail = () => {
      throw new Error("no");
    };
    const early = this.define("early", { fail }, { fail: phase(first) });
    const late = this.define("late", { fail }, { fail: phase(second) });
    await this.manager.update([
      early,
      late,
      this.logging("a", { requires: ["early"] }),
      this.logging("b", { late: ["late"] }),
      this.logging("c")
    ]);
    this.assertArrayEquals(["c"], this.manager.running);
    this.assertArrayEquals(["early.fail: no", "late.fail: no"], this.errors);
    this.assertArrayEquals(["b first", "c first", "b stopped", "c second"], this.log);
  }

  async "test contributions"() {
    const { contributes } = bibliograph.annotation;
    const { bar } = bibliograph.test.runtime.Manager.points;
    const plugin = (id, order) => this.define(id, { list: () => [{ id, order }] }, { list: contributes(bar) });
    const seen = [];
    this.manager.watch(bar, list => seen.push(list.map(({ id }) => id).join()));
    const [a, b] = [plugin("a", 2), plugin("b", 1)];
    await this.manager.update([a, b]);
    await this.manager.update([a]);
    this.assertArrayEquals(["", "a", "b,a", "a"], seen);
    const wrong = this.define("wrong", { list: () => 1 }, { list: contributes(bar) });
    await this.manager.update([a, wrong]);
    this.assertArrayEquals(["a"], this.manager.running);
  }

  async "test actions change only the state of their plugin"() {
    const { handles } = bibliograph.annotation;
    const { run, maybe, ask, slow } = bibliograph.test.runtime.Manager.actions;
    const state = bibliograph.declare.state("a", { number: { init: 0 } });
    const methods = {
      set: (number, { set }) => set({ number }),
      other: (_, { set }) => set({ unknown: 1 }),
      wait: (_, { signal }) => new Promise(() => signal.addEventListener("abort", () => this.log.push("aborted")))
    };
    await this.manager.update([
      this.define("a", methods, { set: handles(run), other: handles(ask), wait: handles(slow) }, { state })
    ]);
    await this.manager.call(run, 5);
    this.assertEquals(5, this.store.get(state.number));
    await this.manager.call(run);
    this.assertUndefined(this.store.get(state.number), "The helpers took the place of a missing argument");
    await this.assertRejects(this.manager.call(ask), /no state key "unknown"/);
    await this.assertRejects(this.manager.call(slow), /longer than 20 ms/);
    this.assertArrayEquals(["aborted"], this.log);
    this.assertUndefined(await this.manager.call(maybe));
    await this.manager.update([]);
    await this.assertRejects(this.manager.call(run), /No plugin handles/);
  }

  async "test several handlers"() {
    const { handles } = bibliograph.annotation;
    const { run, ask } = bibliograph.test.runtime.Manager.actions;
    const plugin = (id, action, answer) => this.define(id, { answer: () => answer }, { answer: handles(action) });
    await this.manager.update([plugin("a", ask, undefined), plugin("b", ask, null), plugin("c", ask, 3)]);
    this.assertNull(await this.manager.call(ask));
    await this.manager.update([plugin("d", run, 1), plugin("e", run, 2)]);
    this.assertArrayEquals(["d"], this.manager.running);
    this.assertMatch(this.errors[0], /Both d.answer and e.answer handle/);
  }

  async "test events"() {
    const { on } = bibliograph.annotation;
    const { happened } = bibliograph.test.runtime.Manager.events;
    const fail = async () => {
      throw new Error("no");
    };
    await this.manager.update([
      this.define("a", { fail }, { fail: on(happened) }),
      this.define("b", { note: data => this.log.push(data) }, { note: on(happened) })
    ]);
    this.manager.emit(happened, ["x", "y"]);
    await Promise.resolve();
    this.assertEquals(1, this.log.length);
    this.assertArrayEquals(["x", "y"], this.log[0]);
    this.assertArrayEquals(["a.fail: no"], this.errors);
  }

  async "test other plugins can only be used as dependencies"() {
    const { observe } = bibliograph.annotation;
    const state = bibliograph.declare.state("a", { number: { init: 0 } });
    const a = this.define("a", {}, {}, { state });
    const b = more => this.define("b", { show: ({ number }) => this.log.push(number) }, { show: observe(state.number) }, more);
    await this.manager.update([a, b()]);
    this.assertMatch(this.errors[0], /does not require "a"/);
    await this.manager.update([a, b({ requires: ["a"] })]);
    this.assertArrayEquals([0], this.log);
  }

  /**
   * @param {Promise<unknown>} promise
   * @param {RegExp} message
   * @returns {Promise<void>}
   */
  async assertRejects(promise, message) {
    let error = null;
    try {
      await promise;
    } catch (caught) {
      error = caught;
    }
    this.assertNotNull(error, "The promise was not rejected");
    this.assertMatch(error.message, message);
  }
}
