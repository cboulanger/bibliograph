/**
 * What the core offers to plugins and extensions. They may use this class, {@link bibliograph.annotation},
 * {@link bibliograph.declare}, {@link bibliograph.Plugin} and their {@link bibliograph.Context}, and nothing else of the
 * core. Incompatible changes increase `PLUGIN_API_VERSION` on the server.
 *
 * **Object IDs** that belong to this interface: `application/toolbar`, `application/toolbar/setup`,
 * `application/toolbar/end`, `application/sidebar`, `application/workspace` and `application/statusbar`, which own the
 * contributions to the points `toolbar`, `setup`, `toolbarEnd`, `sidebar`, `workspace` and `statusbar`.
 */
@qx.decorator.Class({ name: "bibliograph.api", type: "static" })
class api {
  /**
   * Steps of the start.
   *
   * - `setup`: create objects. Other plugins that this one requires have done so already
   * - `ready`: all plugins have finished `setup`, and all contributions are in place
   */
  static phases = bibliograph.declare.phases(["setup", "ready"]);

  /**
   * State of the core.
   *
   * - `user`: `{id, username, name, is_admin}`, or null before login
   * - `libraries`: the libraries the user can reach, as `{id, name, right}`
   * - `library`: ID of the open library, or null
   * - `right`: what the user may do with the open library: "view", "edit", "manage" or null
   */
  static state = bibliograph.declare.state("core", {
    user: { check: "Object", nullable: true },
    libraries: { check: "Array", init: [] },
    library: { check: "String", nullable: true },
    right: { check: ["view", "edit", "manage"], nullable: true }
  });

  /**
   * Parts of the window.
   *
   * - `toolbar`: buttons for what concerns the whole application. Those for items and folders are below their lists, see the
   *   extension points of the plugins that show them
   * - `setup`: entries of the menu "Setup" in the toolbar
   * - `toolbarEnd`: widgets at the right end of the toolbar
   * - `sidebar`: panels at the left edge
   * - `workspace`: pages. They have tabs only if there are several
   * - `statusbar`: short information at the lower edge
   *
   * All parts except the toolbar are invisible while they are empty. A contribution is an object with these entries:
   *
   * - `id`: becomes the object ID below the part. It is the ID of the plugin, or starts with it and a hyphen
   * - `widget`: the widget; for `workspace` a `qx.ui.tabview.Page`, for `setup` a `qx.ui.menu.Button`. It is destroyed when the plugin stops
   * - `order`: a number, 0 by default; smaller ones come first
   */
  static points = bibliograph.declare.points("core", [
    "toolbar",
    "setup",
    "toolbarEnd",
    "sidebar",
    "workspace",
    "statusbar"
  ]);

  /**
   * Actions of the core.
   *
   * - `login({username, password})`; without an argument, it reads the current session again
   * - `logout()`
   * - `openLibrary(id)`
   * - `setColorScheme(choice)`: "light", "dark", or "system" to follow the operating system. The browser remembers it
   */
  static actions = bibliograph.declare.actions("core", { login: {}, logout: {}, openLibrary: {}, setColorScheme: {} });

  /**
   * Events of the core.
   *
   * - `connected`: events of the server arrive from now on. Those sent before are lost, so reload what depends on them
   * - `jobChanged`: `{job}`, a job of the user was submitted, reports progress or has ended
   * - `pluginsChanged`: an administrator has switched plugins on or off
   */
  static events = bibliograph.declare.events("core", {
    connected: { server: "core.connected" },
    jobChanged: { server: "core.job_changed" },
    pluginsChanged: { server: "core.plugins_changed" }
  });
}
