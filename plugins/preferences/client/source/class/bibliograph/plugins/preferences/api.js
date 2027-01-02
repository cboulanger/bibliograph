/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/user/preferences`, and below it `window` with `tabs`. In `tabs`,
 * each setting has its ID, the button beside it `reset-<ID>`, and each section has its ID too.
 * `application/toolbar/admin/preferences-defaults/window/fields` has the defaults for all users with the same IDs, see
 * {@link bibliograph.plugins.preferences.Fields}. `application/toolbar/user/preferences-keys` has the window with the keys of the
 * user, see {@link bibliograph.plugins.preferences.Keys}.
 */
@qx.define.Class({ type: "static" })
class api {
  /**
   * - `values`: what applies for the user, by the IDs of the settings: what the user has chosen, otherwise the default that
   *   administrators have set. Settings that are missing have the default in the code, `init`
   * - `own`: only what the user has chosen
   * - `defaults`: only what administrators have set for everybody
   * - `loaded`: whether the server has sent `values`. Before, nobody can know what the user has chosen
   * - `secrets`: services that need a password or key, as `{id, labels, scope, description, help_url, stored, used_by}`, with
   *   `labels` and `description` by language. The ID starts with that of the plugin and a dot. The `scope` is "user", or "installation" if only administrators can change it
   */
  static state = bibliograph.declare.state("preferences", {
    values: { check: "Object", init: Object.freeze({}) },
    own: { check: "Object", init: Object.freeze({}) },
    defaults: { check: "Object", init: Object.freeze({}) },
    loaded: { check: "Boolean", init: false },
    secrets: { check: "Array", init: Object.freeze([]) }
  });

  /**
   * - `settings`: settings that the window shows. A contribution has the entries `id` (the ID of the plugin, a dot and a
   *   name), `label`, `kind` ("boolean", "choice" or "text"), `init` (the default) and for choices `choices`, as
   *   `{id, label}`
   * - `sections`: further tabs of the window, with the entries `id`, `label`, `widget` and `order`. They follow the tab
   *   "General". A tab is hidden while its widget has the visibility "excluded"
   * - `layout`: split panes and tables whose sizes and columns are remembered for each user. A contribution has the entries
   *   `id` (the ID of the plugin, a dot and a name), `widget` (`qx.ui.splitpane.Pane` or `qx.ui.table.Table`), and for a
   *   table `widths`, the original widths of its columns, as numbers or texts such as "2*". A table needs the column model
   *   `qx.ui.table.columnmodel.Resize`
   */
  static points = bibliograph.declare.points("preferences", ["settings", "sections", "layout"]);

  /**
   * - `set(values)`: changes settings, by their IDs. Null stands for the default. Values can be of any type that JSON
   *   knows, and need no contribution, for example for the citation style that was used last
   * - `setDefaults(values)`: changes the defaults for all users, by the IDs of the settings. Null removes one. Only for
   *   administrators
   * - `reload()`: loads the settings again
   * - `changeSecret(service)`: lets the user enter or delete a password or key. The argument is an entry of `secrets`
   * - `reloadSecrets()`: loads the list of services again
   */
  static actions = bibliograph.declare.actions("preferences", { set: {}, setDefaults: {}, reload: {}, changeSecret: {}, reloadSecrets: {} });

  /**
   * - `changed`: the user has changed settings, perhaps in another window
   * - `defaultsChanged`: an administrator has changed the defaults
   */
  static events = bibliograph.declare.events("preferences", {
    changed: { server: "preferences.changed" },
    defaultsChanged: { server: "preferences.defaults_changed" }
  });
}
