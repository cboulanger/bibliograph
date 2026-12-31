/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/sidebar/folders`, see
 * {@link bibliograph.plugins.folders.Panel}, with `folders-add-top` and `folders-rename` below `toolbar/menu`;
 * `application/workspace/references/list/toolbar/menu/folders-remove-items`. In the panel, a library is
 * `projects/<ID of the project>/tree/<ID of the library>`. Below it, a folder has its key as ID, and an entry of another
 * plugin its `id`.
 *
 * Which folder is open is part of the state `query` of the plugin `references`.
 *
 * @typedef {object} Entry an entry in the tree
 * @property {string} id the ID of the plugin, or starts with it and a hyphen
 * @property {string} label
 * @property {string} icon
 * @property {Record<string, unknown>} query what the table shows if the user clicks on the entry, see the state `query` of
 *   the plugin `references`
 * @property {number} [count] number of items
 * @property {{accepts: () => boolean, execute: (items: string[]) => unknown}} [drop] what happens to items that are dropped
 *   on it. Shows errors itself
 */
@qx.define.Class({ type: "static" })
class api {
  /** Type of a dragged folder. The data is its key */
  static FOLDER = "bibliograph/folder";

  /**
   * - `folders`: all folders of the open library, as `{key, version, name, parent}`, or null while they are loaded
   * - `counts`: `{total, folders}`, how many items the library and each folder have, or null while they are counted. Empty
   *   folders are missing
   * - `project`: ID of the project in which the user has opened the library, which can be in several, or null
   * - `revision`: changes when the folders have to be loaded again
   */
  static state = bibliograph.declare.state("folders", {
    folders: { check: "Array", nullable: true },
    counts: { check: "Object", nullable: true },
    project: { check: "String", nullable: true },
    revision: { check: "Integer", init: 0 }
  });

  /**
   * - `menu`: entries of the menu below the tree, which is also the context menu of the folders and entries in the tree, with
   *   `id`, `widget` and `order`, as those to the parts of the window. They concern the open folder, see the state `query` of
   *   `references`: a right click opens the folder first
   * - `entries`: entries of the tree after the folders of the open library, for example its trash. A contribution has `order` and `entries`, a
   *   `qx.data.Array` of `Entry`. The tree follows its changes
   * - `copying`: what happens to items and folders that are dropped on a library that is not open, or on a folder in it. Only
   *   the first contribution is used. It has the entries `id`, `accepts()`, which tells whether something can be dropped now, and
   *   `execute({source, items, sourceFolder, library, folder})`, which copies from the library `source`, and returns a promise.
   *   There are either `items` or a `sourceFolder`, which is copied with all that is in it. The `folder` is where they go, null
   *   for the library itself. Without a contribution, items and folders can be dropped only in the open library
   */
  static points = bibliograph.declare.points("folders", ["menu", "entries", "copying"]);

  /**
   * - `save(change)`: creates or changes a folder, with the entries `key`, `version`, `name` and `parent`; returns the key
   * - `remove(folder)`: deletes a folder and those in it
   * - `changeMembership({items, add, remove})`: puts items into the folders `add` and takes them out of `remove`
   * - `openProject(id)`: from now on, libraries are open in this project, if they are in it. Does not open one
   * - `reload()`: loads the folders again, those of all libraries that the user has expanded
   */
  static actions = bibliograph.declare.actions("folders", { save: {}, remove: {}, changeMembership: {}, openProject: {}, reload: {} });
}
