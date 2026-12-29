/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/workspace/references/editor/duplicates`, see
 * {@link bibliograph.plugins.duplicates.DuplicatesPage}.
 */
@qx.define.Class({ type: "static" })
class api {
  /**
   * State of the plugin.
   *
   * - `overview`: `{total}`, how many items of the open library have duplicates in it, or null while they are counted. The number
   *   is null if there is no copy of the library on the server
   */
  static state = bibliograph.declare.state("duplicates", {
    overview: { check: "Object", nullable: true }
  });
}
