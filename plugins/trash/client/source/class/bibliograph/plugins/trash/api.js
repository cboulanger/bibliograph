/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `trash` below the open library in the tree of `folders`, on which items can be dropped,
 * `application/sidebar/folders/toolbar/menu/trash-empty` and `application/workspace/references/list/toolbar/menu/trash-restore`.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.trash.api", type: "static" })
class api {
  /** - `total`: number of items in the trash of the open library, or null while it is loaded */
  static state = bibliograph.declare.state("trash", { total: { check: "Integer", nullable: true } });

  /**
   * - `move({items, trashed})`: moves items into the trash, or with `trashed: false` back
   * - `empty()`: deletes everything in the trash for good
   */
  static actions = bibliograph.declare.actions("trash", { move: {}, empty: {} });
}
