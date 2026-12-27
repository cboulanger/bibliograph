/** What the plugin manager knows about dependencies, see {@link bibliograph.plugins.access_admin.Dependencies} */
@qx.decorator.Class()
class Dependencies extends qx.dev.unit.TestCase {
  /**
   * @param {string} id
   * @param {string[]} needs
   * @param {string} [status]
   * @param {boolean} [enabled]
   * @returns {bibliograph.plugins.access_admin.Dependencies.PluginInfo}
   */
  #plugin(id, needs, status = "running", enabled = true) {
    return { id, name: id.toUpperCase(), needs, status, enabled };
  }

  /** Also through others, in circles, and without those that are not installed */
  "test which plugins belong together"() {
    const { neededBy, dependents } = bibliograph.plugins.access_admin.Dependencies;
    const ids = found => found.map(({ id }) => id).join();
    const plugins = [this.#plugin("c", ["b"]), this.#plugin("b", ["a", "missing"]), this.#plugin("a", ["b"]), this.#plugin("d", [])];
    this.assertEquals("a,b", ids(neededBy(plugins, "c")));
    this.assertEquals("b", ids(neededBy(plugins, "a")));
    this.assertEquals("b,c", ids(dependents(plugins, "a")));
    this.assertEquals("", ids(dependents(plugins, "d")));
    this.assertEquals("", ids(neededBy(plugins, "missing")));
  }

  /** Only what somebody has switched off is off, not what has an error */
  "test which plugins are off"() {
    const { isOff } = bibliograph.plugins.access_admin.Dependencies;
    const plugins = [
      this.#plugin("off", [], "stopped", false),
      this.#plugin("middle", ["off"], "blocked"),
      this.#plugin("end", ["middle"], "blocked"),
      this.#plugin("broken", [], "failed"),
      this.#plugin("waiting", ["broken"], "blocked"),
      this.#plugin("incomplete", ["missing"], "blocked"),
      this.#plugin("fine", [])
    ];
    this.assertEquals("off,middle,end", plugins.filter(plugin => isOff(plugins, plugin)).map(({ id }) => id).join());
  }
}
