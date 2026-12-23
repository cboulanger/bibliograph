/** Unit tests of {@link bibliograph.runtime.Store} */
@qx.decorator.Class({ name: "bibliograph.test.runtime.Store" })
class StoreTest extends qx.dev.unit.TestCase {
  /** @type {string[]} */
  #errors = [];

  /** Creates an empty store with the keys that most tests use */
  setUp() {
    this.#errors = [];
    this.keys = bibliograph.declare.state("test", {
      a: { check: "Integer", init: 1 },
      b: { check: "Integer", init: 0 },
      c: { check: "Integer", init: 0 },
      item: { check: "String" }
    });
    this.store = new bibliograph.runtime.Store({
      report: (label, error) => this.#errors.push(`${label}: ${error.message}`),
      check: bibliograph.StateValue.matches
    });
  }

  /**
   * @param {string} kind
   * @param {bibliograph.runtime.Declaration} key
   * @param {bibliograph.runtime.Declaration[]} from
   * @param {Function} run
   * @param {boolean} [editable]
   * @returns {bibliograph.runtime.Store.Rule}
   */
  rule(kind, key, from, run, editable = false) {
    return { label: `rule ${key.name}`, kind, key, from, run, editable };
  }

  "test observers see one complete change"() {
    const { a, b, c } = this.keys;
    // In the wrong order on purpose
    this.store.add([a, b, c], [
      this.rule("computed", c, [a, b], values => values.a + values.b),
      this.rule("computed", b, [a], values => values.a * 10)
    ]);
    const seen = [];
    this.store.observe({ label: "observer", from: [a, b, c], run: values => seen.push(Object.values(values).join()) });
    this.store.set(new Map([[a, 2]]));
    this.store.set(new Map([[a, 2]]));
    this.assertArrayEquals(["1,10,11", "2,20,22"], seen);
  }

  "test observers cannot change the state"() {
    const { a, b } = this.keys;
    this.store.add([a, b], []);
    this.store.observe({ label: "bad", from: [a], run: values => this.store.set(new Map([[b, values.a]])) });
    const seen = [];
    this.store.observe({ label: "good", from: [a], run: values => seen.push(values.a) });
    this.store.set(new Map([[a, 5]]));
    this.assertEquals(0, this.store.get(b));
    this.assertArrayEquals([1, 5], seen, "An error in one observer affects another");
    this.assertEquals(2, this.#errors.length);
    this.assertMatch(this.#errors[0], /^bad: Observers cannot change the state \(test.b\)/);
  }

  "test computed values"() {
    const { a, b, c } = this.keys;
    this.store.add([a, b, c], [
      this.rule("computed", b, [a], values => values.a * 10, true),
      this.rule("computed", c, [a], () => "wrong type")
    ]);
    this.assertException(() => this.store.set(new Map([[c, 1]])), Error, /follows from other keys/);
    this.assertMatch(this.#errors[0], /^rule c: .*cannot have the value "wrong type"/);
    this.store.set(new Map([[b, 7]]));
    this.assertEquals(7, this.store.get(b));
    this.store.set(new Map([[a, 2]]));
    this.assertEquals(20, this.store.get(b), "The value has to be reset when its source changes");
  }

  "test types are checked"() {
    const { a, b, item } = this.keys;
    this.store.add([a, b, item], []);
    for (const value of ["x", "1", 1.5, null, undefined]) {
      this.assertException(() => this.store.set(new Map([[b, 3], [a, value]])), TypeError);
    }
    this.assertEquals(0, this.store.get(b), "A refused change was carried out in part");
    this.store.set(new Map([[item, "x"]]));
    this.store.set(new Map([[item, null]]));
    this.assertNull(this.store.get(item));
  }

  "test circular and competing rules are refused"() {
    const { a, b } = this.keys;
    const circle = [this.rule("computed", a, [b], () => 1), this.rule("computed", b, [a], () => 1)];
    this.assertException(() => this.store.add([a, b], circle), Error, /test.a → test.b → test.a/);
    const twice = [this.rule("computed", a, [b], () => 1), this.rule("loaded", a, [b], () => 1)];
    this.assertException(() => this.store.add([a, b], twice), Error, /Both/);
    this.assertException(() => this.store.add([b], [circle[0]]), Error, /belongs to another plugin/);
  }

  async "test outdated answers are dropped"() {
    const { a, item } = this.keys;
    const waiting = new Map();
    const load = ({ a: number }, { signal }) =>
      new Promise((resolve, reject) => waiting.set(number, { signal, resolve, reject }));
    this.store.add([a, item], [this.rule("loaded", item, [a], load)]);
    this.store.set(new Map([[a, 2]]));
    this.store.set(new Map([[a, 3]]));
    this.assertTrue(waiting.get(2).signal.aborted);
    waiting.get(3).resolve("new");
    waiting.get(2).resolve("old");
    waiting.get(1).reject(new Error("aborted"));
    await this.store.settled();
    this.assertEquals("new", this.store.get(item));

    this.store.set(new Map([[a, 4]]));
    this.assertNull(this.store.get(item), "The old value is still there while the new one is loaded");
    waiting.get(4).reject(new Error("no answer"));
    await this.store.settled();
    this.assertArrayEquals(["rule item: no answer"], this.#errors);
  }

  "test removing keys and observers"() {
    const { a, b } = this.keys;
    const remove = this.store.add([a, b], [this.rule("computed", b, [a], values => values.a)]);
    let calls = 0;
    const stop = this.store.observe({ label: "observer", from: [b], run: () => calls++ });
    stop();
    this.store.set(new Map([[a, 2]]));
    this.assertEquals(1, calls);
    remove();
    this.assertException(() => this.store.get(a), Error, /does not run/);
    this.store.add([a, b], [this.rule("computed", b, [a], values => values.a)]);
    this.assertEquals(1, this.store.get(b));
  }
}
