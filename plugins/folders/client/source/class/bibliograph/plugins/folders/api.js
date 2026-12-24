/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/sidebar/folders` with `tree`, `add`, `rename` and `delete`, and
 * `application/toolbar/folders-remove-items`. A folder in the tree has its key as ID, below `tree`.
 *
 * Which folder is open is part of the state `query` of the plugin `references`.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.folders.api", type: "static" })
class api {
  /** Type of a dragged folder. The data is its key */
  static FOLDER = "bibliograph/folder";

  /**
   * - `folders`: all folders of the open library, as `{key, version, name, parent}`, or null while they are loaded
   * - `revision`: changes when the folders have to be loaded again
   */
  static state = bibliograph.declare.state("folders", {
    folders: { check: "Array", nullable: true },
    revision: { check: "Integer", init: 0 }
  });

  /**
   * - `save(change)`: creates or changes a folder, with the entries `key`, `version`, `name` and `parent`; returns the key
   * - `remove(folder)`: deletes a folder and those in it
   * - `changeMembership({items, add, remove})`: puts items into the folders `add` and takes them out of `remove`
   * - `reload()`: loads the folders again
   */
  static actions = bibliograph.declare.actions("folders", { save: {}, remove: {}, changeMembership: {}, reload: {} });
}
