/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/workspace/references/editor/locations`, see
 * {@link bibliograph.plugins.locations.LocationsPage}.
 */
@qx.define.Class({ type: "static" })
class api {
  /**
   * State of the plugin.
   *
   * - `overview`: `{total}`, how many items of the open library have copies that differ, or null while they are counted. The number
   *   is null if no item has copies, or if there is no copy of the library on the server
   * - `progress`: tells how far an update of many items is, or is an empty string
   * - `countRevision`: changes when the items have to be counted again
   */
  static state = bibliograph.declare.state("locations", {
    overview: { check: "Object", nullable: true },
    progress: { check: "String", init: "" },
    countRevision: { check: "Integer", init: 0 }
  });

  /**
   * - `count()`: counts the items whose copies differ again
   * - `update({items, clear, complete, libraries})`: updates the copies of many items of the open library, where it is clear which
   *   value is right. `clear` takes over linked, newer and missing values, `complete` more complete ones. `libraries` has the
   *   IDs of the libraries that may change. Returns a promise of `{items, problems, more_problems}`, with the number of items
   */
  static actions = bibliograph.declare.actions("locations", { count: {}, update: {} });
}
