/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/workspace/references` (the page), and in it `table` and `editor`;
 * `application/toolbar/references-library`, `-add`, `-delete` and `-reload`.
 *
 * **Drag and drop:** rows of the table can be dragged. The data has the type {@link #ITEMS}.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.references.api", type: "static" })
class api {
  /** Type of dragged items. The data is an array of their keys */
  static ITEMS = "bibliograph/items";

  /**
   * State of the plugin.
   *
   * - `info`: `{schema, can_edit}` of the open library, or null while it is loaded
   * - `editable`: whether the user can change the open library
   * - `problem`: why the latest changes of the system that the library belongs to are missing, or an empty string
   * - `query`: which items the table shows, as parameters of the route `find_items`, for example `{folder}`. With
   *   `search`, it shows what this search finds, with `trashed`, the trash
   * - `selection`: keys of the selected items
   * - `item`: the item if exactly one is selected, or null, also for a moment while it is loaded
   * - `revision`: changes when lists of items have to be loaded again
   */
  static state = bibliograph.declare.state("references", {
    info: { check: "Object", nullable: true },
    editable: { check: "Boolean", init: false },
    problem: { check: "String", init: "" },
    query: { check: "Object", init: Object.freeze({}) },
    selection: { check: "Array", init: Object.freeze([]) },
    item: { check: "Object", nullable: true },
    revision: { check: "Integer", init: 0 },
    itemRevision: { check: "Integer", init: 0 },
    refreshes: { check: "Integer", init: 0 }
  });

  /**
   * - `show(query)`: shows other items in the table, see the state `query`
   * - `select(keys)`: selects items
   * - `add(type)`: creates an item in the folder that is shown, and selects it
   * - `discard(keys)`: the user wants to delete items. A plugin that has a trash handles it and returns true. If it returns
   *   something else, or if there is no such plugin, the items are deleted for good after a question
   * - `remove(versions)`: deletes items for good; the argument has the versions by the keys
   * - `reload({item})`: loads the table again, with `item` also the selected item
   * - `refresh()`: fetches the latest changes from the system that the library belongs to
   */
  static actions = bibliograph.declare.actions("references", {
    show: {},
    select: {},
    add: {},
    discard: { optional: true },
    remove: {},
    reload: {},
    refresh: {}
  });

  /**
   * `changed`: `{library, version, items, many, folders, names}`, somebody has changed the content of a library.
   * `items` contains the keys, unless there are too `many`; `folders` and `names` are true if those have changed
   */
  static events = bibliograph.declare.events("references", { changed: { server: "library.changed" } });
}
