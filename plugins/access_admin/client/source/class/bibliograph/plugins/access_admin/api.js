/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: below `application/toolbar/admin`, `access_admin-access/window` with the sections
 * `projects`, `users` and `groups`, `access_admin-plugins/window` with `plugins`, `access_admin-libraries/window` with
 * `libraries`, and `access_admin-general/window/details/settings` with the settings of the core. For managers of projects, `application/toolbar/user/access_admin` opens the first of these windows. Each section
 * has `list` and `add`, and in `details` the fields of the selected entry.
 * In the section `plugins`, `search` is the field that filters the list, the headers of the groups are `list/group-<category>`,
 * and `details` is a {@link bibliograph.plugins.access_admin.PluginPane}: `details/enabled` is the switch, and
 * `details/tabs/system`, `details/tabs/settings` and `details/tabs/info` are the tabs.
 * `access_admin-access/window/share` is the window for sharing a library, see {@link bibliograph.plugins.access_admin.ShareWindow},
 * and `application/toolbar/library` has the entries `access_admin-share`, `-rename`, `-settings` and `-delete`.
 * If there are several types of libraries, `libraries` has the menu button `add-menu` instead of `add`, with an entry for each
 * type, such as `add-menu/local`.
 * The settings of a plugin are in `details/settings/form`, those that a plugin has for a library in `details/settings-<plugin>`, see
 * {@link bibliograph.plugins.access_admin.SettingsForm}.
 */
@qx.define.Class({ type: "static" })
class api {
  /**
   * - `overview`: `{is_admin, users, groups, projects, libraries, kinds}`, what the user may administrate, or null while it
   *   is loaded
   * - `plugins`: all plugins, with their settings as `{fields, values, can_check}` or null. Empty for other users than
   *   administrators
   * - `librarySettings`: `{library, plugin, plugin_name, for_managers, fields, values, stored, can_check}` for each library and
   *   plugin that has settings for it, see {@link bibliograph.plugins.access_admin.SettingsForm}. Managers get only those with
   *   `for_managers`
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
