/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `clipboard-copy` and `clipboard-paste` below
 * `application/workspace/references/list/toolbar/menu`, `clipboard-copy-folder` and `clipboard-paste-folder` below
 * `application/sidebar/folders/toolbar/menu`, and `clipboard` below `application/workspace/references/list/toolbar/status`,
 * which shows the progress.
 */
@qx.define.Class({ type: "static" })
class api {
  /**
   * - `content`: `{library, items}` or `{library, folder}`, what was copied, or null
   * - `progress`: text about the copying that is under way, or an empty string
   */
  static state = bibliograph.declare.state("clipboard", {
    content: { check: "Object", nullable: true },
    progress: { check: "String", init: "" }
  });

  /**
   * - `copy(keys)`: remembers items of the open library
   * - `copyFolder(key)`: remembers a folder of the open library
   * - `copyTo({source, items, sourceFolder, library, folder})`: copies either `items` or a `sourceFolder` with all that is in it
   *   from the library `source` to another one, there into the `folder`, or into none if it is null. Returns the result of the
   *   server
   * - `paste()`: puts items into the open folder. If they come from another library, or if it is a folder, copies them to the
   *   open library, and returns the result of the server. A folder of the open library cannot be pasted
   */
  static actions = bibliograph.declare.actions("clipboard", { copy: {}, copyFolder: {}, copyTo: {}, paste: {} });
}
