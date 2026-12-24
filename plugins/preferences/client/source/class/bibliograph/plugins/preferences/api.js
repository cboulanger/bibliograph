/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/preferences`, and below it `window` with `tabs`. In `tabs`, each
 * setting has its ID, and each section too.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.preferences.api", type: "static" })
class api {
  /**
   * `values`: what the user has changed, by the IDs of the settings. Settings that are missing have their default
   */
  static state = bibliograph.declare.state("preferences", { values: { check: "Object", init: Object.freeze({}) } });

  /**
   * - `settings`: settings that the window shows. A contribution has the entries `id` (the ID of the plugin, a dot and a
   *   name), `label`, `kind` ("boolean", "choice" or "text"), `init` (the default) and for choices `choices`, as
   *   `{id, label}`
   * - `sections`: further tabs of the window, with the entries `id`, `label` and `widget`
   */
  static points = bibliograph.declare.points("preferences", ["settings", "sections"]);

  /**
   * - `set(values)`: changes settings, by their IDs. Null stands for the default. Values can be of any type that JSON
   *   knows, and need no contribution, for example for the width of a column
   * - `reload()`: loads the settings again
   */
  static actions = bibliograph.declare.actions("preferences", { set: {}, reload: {} });

  /** `changed`: the user has changed settings, perhaps in another window */
  static events = bibliograph.declare.events("preferences", { changed: { server: "preferences.changed" } });
}
