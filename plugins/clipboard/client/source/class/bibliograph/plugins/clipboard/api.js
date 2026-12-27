/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `clipboard-copy` and `clipboard-paste` below
 * `application/workspace/references/list/toolbar/menu`, and `clipboard` below `application/workspace/references/list/toolbar/status`,
 * which shows the progress.
 */
@qx.decorator.Class({ type: "static" })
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
   * - `copyTo({source, items, library, folder})`: copies items of the library `source` to another one, there into the folder,
   *   or into none if it is null. Returns the result of the server
   * - `paste()`: puts them into the open folder, or copies them to the open library if they come from another one. Returns
   *   the result of the server in the second case
   */
  static actions = bibliograph.declare.actions("clipboard", { copy: {}, copyTo: {}, paste: {} });
}
