/**
 * What the dependencies between plugins mean for switching them on and off.
 *
 * @typedef {{id: string, name: string, needs: string[], enabled: boolean, status: "running"|"stopped"|"blocked"|"failed"}} PluginInfo
 */
@qx.decorator.Class({ type: "static" })
class Dependencies {
  /**
   * @param {PluginInfo[]} plugins all that are installed
   * @param {string} id
   * @returns {PluginInfo[]} those that the plugin needs, directly or through others
   */
  static neededBy(plugins, id) {
    return Dependencies.#follow(plugins, id, plugin => plugins.filter(other => plugin.needs.includes(other.id)));
  }

  /**
   * @param {PluginInfo[]} plugins all that are installed
   * @param {string} id
   * @returns {PluginInfo[]} those that need the plugin, directly or through others
   */
  static dependents(plugins, id) {
    return Dependencies.#follow(plugins, id, plugin => plugins.filter(other => other.needs.includes(plugin.id)));
  }

  /**
   * Whether a plugin is off, because it was switched off itself or something that it needs. A plugin that cannot run for
   * another reason, such as an error, is not off
   *
   * @param {PluginInfo[]} plugins all that are installed
   * @param {PluginInfo} plugin
   * @returns {boolean}
   */
  static isOff(plugins, plugin) {
    const { id, enabled, status } = plugin;
    return !enabled || (status === "blocked" && Dependencies.neededBy(plugins, id).some(other => !other.enabled));
  }

  /**
   * @param {PluginInfo[]} plugins
   * @param {string} id where to start. It is not part of the result
   * @param {(plugin: PluginInfo) => PluginInfo[]} next
   * @returns {PluginInfo[]} sorted by name
   */
  static #follow(plugins, id, next) {
    const found = new Set();
    const waiting = plugins.filter(plugin => plugin.id === id);
    while (waiting.length) {
      for (const plugin of next(waiting.pop())) {
        if (plugin.id !== id && !found.has(plugin)) {
          found.add(plugin);
          waiting.push(plugin);
        }
      }
    }
    return [...found].sort((a, b) => a.name.localeCompare(b.name));
  }
}
