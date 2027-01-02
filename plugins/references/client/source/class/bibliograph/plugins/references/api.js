/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/workspace/references` (the page), and in it `list` and `editor`, see
 * {@link bibliograph.plugins.references.ListView} and {@link bibliograph.plugins.references.Editor};
 * `application/toolbar/references-new`, `references-import`, `references-query` and `references-tools`.
 *
 * **Places for other plugins:** actions with items belong to `points.itemMenu`. Those that ask databases or the graph are also in
 * `points.queryMenu`, and others that users should find easily in `points.toolsMenu`. Ways to get new items belong to
 * `points.importMenu`.
 *
 * **Names:** a plugin can contribute to `points.names` how users link a name with entries of authority files. Then there is
 * a button beside each name.
 *
 * **Comparing items:** {@link bibliograph.plugins.references.ComparisonTable} shows items side by side and lets the user choose values,
 * and {@link bibliograph.plugins.references.ResultLine} tells what has happened, with a button to undo it.
 *
 * **Drag and drop:** rows of the table can be dragged. The data has the type {@link #ITEMS}.
 */
@qx.define.Class({ type: "static" })
class api {
  /** Type of dragged items. The data is an array of their keys */
  static ITEMS = "bibliograph/items";

  /**
   * State of the plugin.
   *
   * - `info`: `{schema, can_edit, can_add_files}` of the open library, or null while it is loaded
   * - `editable`: whether the user can change the open library
   * - `problem`: why the latest changes of the system that the library belongs to are missing, or an empty string
   * - `query`: which items the table shows, as parameters of the route `find_items`, for example `{folder}`. With
   *   `search`, it shows what this search finds, with `trashed`, the trash
   * - `selection`: keys of the selected items
   * - `item`: the item if exactly one is selected, or null, also for a moment while it is loaded
   * - `page`: ID of the page of the editor that the user has chosen last. The editor shows another one while the library does not
   *   have this one
   * - `children`: `{item, list}`, the notes and attachments of the selected item, or null while they are loaded
   * - `people`: `{item, list}`, who has created and changed the selected item, or null while this is loaded and for visitors
   * - `revision`: changes when lists of items have to be loaded again
   */
  static state = bibliograph.declare.state("references", {
    info: { check: "Object", nullable: true },
    editable: { check: "Boolean", init: false },
    problem: { check: "String", init: "" },
    query: { check: "Object", init: Object.freeze({}) },
    selection: { check: "Array", init: Object.freeze([]) },
    item: { check: "Object", nullable: true },
    page: { check: "String", init: "main" },
    children: { check: "Object", nullable: true },
    people: { check: "Object", nullable: true },
    revision: { check: "Integer", init: 0 },
    itemRevision: { check: "Integer", init: 0 },
    refreshes: { check: "Integer", init: 0 },
    infoRevision: { check: "Integer", init: 0 }
  });

  /**
   * - `itemMenu`, `importMenu`: entries of the menu below the table, which is also the context menu of the items, and of the
   *   menu "Import" in the toolbar. Contributions have the entries `id`, `widget` and `order`, as those to the parts of the
   *   window. Entries of `itemMenu` concern the state `selection`: a right click on another item selects it first
   * - `newMenu`, `queryMenu`, `toolsMenu`: entries of the menus "New", "Query" and "Tools" in the toolbar, with a `section`.
   *   `newMenu` has the sections `items` and `other`; the others have `items` for actions with the selected items, and `all` for
   *   what concerns all libraries. An action with items has the same command in `itemMenu`. "Tools" is for what fits in no other
   *   menu, and is hidden while no plugin contributes to it
   * - `location`: the same with labels that tell what the table shows, after the name of the library, for example "› Folder"
   * - `status`: the same with labels beside the number of items, for example for progress
   * - `names`: contributions have the entries `id`, `edit` and `files`. Only the first contribution is used.
   *   `edit({printed, kind, pids, editable, isSingle})` lets the user edit the links of a name. `printed` has the parts of the printed
   *   name: family and given name of a person, otherwise the whole name. `kind` is what it stands for, see `EntityKind` on
   *   the server. `pids` are its present identifiers; the first one that has a name gives the name that is shown. If the
   *   user can only look at them, `editable` is false. It returns a promise of `{printed, pids, name}`, with the name to
   *   show, or of null if nothing shall change. With `isSingle`, the name can have only one link.
   *   `files()` returns a promise of `{prefix, label}` for each authority file: how its identifiers begin, and its name
   * - `editorPages`: pages of the editor beside "Main" and "About", for a part of the item or what belongs to it.
   *   Contributions have the entries `id`, `widget` and `order`, as those to the parts of the window, and also `label`,
   *   `show(item, editable, setNumber)`, which is called whenever the editor shows an item or a new version of it, and with
   *   null when it shows none, and `isOffered(schema)`, which tells whether libraries with this schema have the page. `show` can
   *   call `setNumber(number)`, also later, and the number then appears beside the label
   * - `viewers`: ways to show or edit a note or an attachment, beside the list and in browser windows. A contribution has the
   *   entries `id` (as those to the parts of the window), `label`, `kind` ("note" or "attachment"), `order`, and:
   *   `accepts(child)` tells whether it can show this {@link bibliograph.plugins.references.Child}. If it returns a text, the user
   *   sees the button disabled, with the text as the reason. The first one that returns true is used at first.
   *   `create()` returns a new widget, because each window needs its own. The widget has the method `showChild(child)`, which is
   *   called for another child, and again whenever the present one has changed. It can have the method `finish()`, which is
   *   called before the child is replaced or the window is closed, for an editor also when its page moves to another browser
   *   window, and saves what the user has not finished. If it is `focusable`,
   *   it gets the focus in a new window.
   *   `isEditor` is true if the user can change the child in it, with `child.saveNote(from, to)`. New notes are opened with
   *   the first editor
   * - `attachmentButtons`: what users can do with the selected attachment, below the list of attachments. Contributions have the
   *   entries `id`, `widget` and `order`, as those to the parts of the window, and `show(child)`, which is called whenever another
   *   {@link bibliograph.plugins.references.Child} is selected or the present one has changed, and with null if there is none
   */
  static points = bibliograph.declare.points("references", [
    "itemMenu",
    "newMenu",
    "importMenu",
    "queryMenu",
    "toolsMenu",
    "location",
    "status",
    "names",
    "editorPages",
    "viewers",
    "attachmentButtons"
  ]);

  /**
   * - `show(query)`: shows other items in the table, see the state `query`
   * - `select(keys)`: selects items
   * - `add(type)`: creates an item in the folder that is shown, and selects it
   * - `edit({key, parts})`: saves a change of the item in the editor. `parts` has the parts of the item with the value that
   *   the user has seen before and the new one, for example `{statements: {from, to}}`. Changes of others are kept, see
   *   {@link bibliograph.plugins.references.Draft}. The editor shows the result or the problem
   * - `showPage(id)`: shows a page of the editor, for example `main` or a contribution to `editorPages`. While
   *   no item is shown, the page appears with the next one
   * - `discard(keys)`: the user wants to delete items. A plugin that has a trash handles it and returns true. If it returns
   *   something else, or if there is no such plugin, the items are deleted for good after a question
   * - `remove(versions)`: deletes items for good; the argument has the versions by the keys
   * - `reload({item, info})`: loads the table again, with `item` also the selected item, with `info` also what the library
   *   allows
   * - `recognizeText({key, reason})`: a plugin needs the text of an attached PDF that has none. `reason` tells this to the user. A
   *   plugin with text recognition asks how to do it, and returns the key of the attachment with the text when it is ready, or null
   *   if the user has stopped it. Without such a plugin, the result is undefined
   * - `listAuthorityFiles()`: returns a promise of `{prefix, label}` for each authority file, see `points.names`, to name the links of
   *   items as the editor does
   * - `refresh()`: fetches the latest changes from the system that the library belongs to
   */
  static actions = bibliograph.declare.actions("references", {
    show: {},
    select: {},
    add: {},
    edit: {},
    showPage: {},
    discard: { optional: true },
    remove: {},
    reload: {},
    recognizeText: { optional: true },
    listAuthorityFiles: {},
    refresh: {}
  });

  /**
   * Where the row of an item is in the page, for the tour of the plugin `demo`
   *
   * @param {string} key
   * @returns {{left: number, top: number, width: number, height: number}|null} in pixels, null if the row cannot be seen
   */
  static getRowArea(key) {
    return qx.core.Id.getQxObject("application/workspace/references/list/table")?.getRowArea(key) ?? null;
  }

  /**
   * `changed`: `{library, version, items, many, folders, names}`, somebody has changed the content of a library.
   * `items` contains the keys, unless there are too `many`; `folders` and `names` are true if those have changed
   */
  static events = bibliograph.declare.events("references", { changed: { server: "library.changed" } });
}
