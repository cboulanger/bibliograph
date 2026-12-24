/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/access_admin`, and below it `window` with the sections `users`,
 * `groups`, `projects` and `libraries`. Each section has `list` and `add`, and in `details` the fields of the selected entry.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.access_admin.api", type: "static" })
class api {
  /**
   * `overview`: `{is_admin, users, groups, projects, libraries, kinds}`, what the user may administrate, or null while it is
   * loaded
   */
  static state = bibliograph.declare.state("access_admin", { overview: { check: "Object", nullable: true } });

  /**
   * - `change(operation, parameters)`: calls a route of the plugin that changes something, and returns its answer
   * - `reload()`: loads the overview again
   */
  static actions = bibliograph.declare.actions("access_admin", { change: {}, reload: {} });

  /** `changed`: somebody has changed users, groups, projects or libraries */
  static events = bibliograph.declare.events("access_admin", { changed: { server: "access_admin.changed" } });
}
