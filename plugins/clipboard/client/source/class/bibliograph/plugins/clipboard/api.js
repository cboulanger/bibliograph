/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/clipboard-copy` and `-paste`, and
 * `application/statusbar/clipboard`, which shows the progress.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.clipboard.api", type: "static" })
class api {
  /**
   * - `content`: `{library, items}`, what was copied, or null
   * - `progress`: text about the copying that is under way, or an empty string
   */
  static state = bibliograph.declare.state("clipboard", {
    content: { check: "Object", nullable: true },
    progress: { check: "String", init: "" }
  });

  /**
   * - `copy(keys)`: remembers items of the open library
   * - `paste()`: puts them into the open folder, or copies them to the open library if they come from another one. Returns
   *   the result of the server in the second case
   */
  static actions = bibliograph.declare.actions("clipboard", { copy: {}, paste: {} });
}
