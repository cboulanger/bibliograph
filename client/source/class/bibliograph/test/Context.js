/** Unit tests of {@link bibliograph.Context} */
@qx.define.Class()
class Context extends qx.dev.unit.TestCase {
  /** @type {string[]} */
  #errors = [];

  /** Creates the context of a plugin with the state `a` */
  setUp() {
    this.#errors = [];
    this.keys = bibliograph.declare.state("test", { a: { check: "Integer", init: 1 } });
    const report = (label, error) => this.#errors.push(`${label}: ${error.message}`);
    this.store = new bibliograph.runtime.Store({ report, check: bibliograph.StateValue.matches });
    this.store.add([this.keys.a], []);
    this.scope = new bibliograph.runtime.Scope();
    this.context = new bibliograph.Context({ getStore: () => this.store }, null, { id: "test" }, this.scope);
  }

  /** Listeners hear only about changes of the answer */
  "test a condition follows the state"() {
    const { a } = this.keys;
    const condition = this.context.condition([a], values => values.a > 2);
    const heard = [];
    condition.addListener("changeValue", event => heard.push(event.getData()));
    this.assertFalse(condition.getValue());
    [2, 3, 4, 0].forEach(value => this.store.set([[a, value]]));
    this.assertJsonEquals([true, false], heard);
  }

  "test an error in a condition counts as false"() {
    const { a } = this.keys;
    const condition = this.context.condition([a], values => {
      if (values.a === 2) {
        throw new Error("Two");
      }
      return true;
    });
    this.assertTrue(condition.getValue());
    this.store.set([[a, 2]]);
    this.assertFalse(condition.getValue());
    this.assertEquals("test condition: Two", this.#errors.join());
  }

  async "test a condition ends with its plugin"() {
    const condition = this.context.condition([this.keys.a], () => true);
    await this.scope.close(() => {});
    this.assertTrue(condition.isDisposed());
    this.store.set([[this.keys.a, 5]]);
    this.assertEquals(0, this.#errors.length);
  }
}
