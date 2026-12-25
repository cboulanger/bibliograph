/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/setup/access_admin`, and below it `window` with the sections `users`,
 * `groups`, `projects`, `libraries` and `plugins`. Each section has `list` and `add`, and in `details` the fields of the selected entry.
 * The settings of a plugin are in `details/settings`, those that a plugin has for a library in `details/settings-<plugin>`, see
 * {@link bibliograph.plugins.access_admin.SettingsForm}.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.access_admin.api", type: "static" })
class api {
  /**
   * - `overview`: `{is_admin, users, groups, projects, libraries, kinds}`, what the user may administrate, or null while it
   *   is loaded
   * - `plugins`: all plugins, with their settings as `{fields, values, can_check}` or null. Empty for other users than
   *   administrators
   * - `librarySettings`: `{library, plugin, fields, values, stored, can_check}` for each library and plugin that has settings
   *   for it, see {@link bibliograph.plugins.access_admin.SettingsForm}. Empty for other users than administrators
   */
  static state = bibliograph.declare.state("access_admin", {
    overview: { check: "Object", nullable: true },
    plugins: { check: "Array", init: Object.freeze([]) },
    librarySettings: { check: "Array", init: Object.freeze([]) }
  });

  /**
   * - `change(operation, parameters)`: calls a route of the plugin that changes something, and returns its answer
   * - `reload()`: loads the overview and the plugins again
   */
  static actions = bibliograph.declare.actions("access_admin", { change: {}, reload: {} });

  /** `changed`: somebody has changed users, groups, projects or libraries */
  static events = bibliograph.declare.events("access_admin", { changed: { server: "access_admin.changed" } });
}
