/** Unit tests of what the core does with the address of the page */
@qx.define.Class()
class Address extends qx.dev.unit.TestCase {
  /** @type {string} the address before the test */
  #before;

  setUp() {
    this.#before = window.location.href;
  }

  tearDown() {
    window.history.replaceState(window.history.state, "", this.#before);
  }

  /** Each plugin follows only its own links */
  "test takes one parameter out of the address and leaves the others"() {
    window.history.replaceState({ mine: 1 }, "", "#library=books&manual=a/b.md:c%20d&id2=x");
    this.assertNull(bibliograph.api.takeFromAddress("id"));
    this.assertEquals("a/b.md:c%20d", bibliograph.api.takeFromAddress("manual"));
    this.assertEquals("#library=books&id2=x", window.location.hash);
    this.assertEquals(1, window.history.state.mine);
    this.assertNull(bibliograph.api.takeFromAddress("manual"));
  }

  /** No lonely "#" stays */
  "test takes the last parameter"() {
    window.history.replaceState(null, "", "#manual=a");
    bibliograph.api.takeFromAddress("manual");
    this.assertEquals("", window.location.hash);
    this.assertFalse(window.location.href.endsWith("#"));
  }
}
