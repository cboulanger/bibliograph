/**
 * What the plugin offers to extensions and to plugins that require it. What users can enter is described in
 * `server/language.py`.
 *
 * **Object IDs** that others may use: `application/toolbar/end/search`, see
 * {@link bibliograph.plugins.search.SearchBox}, with `find/search-here`, `find/search-all` and `find/search-save`; `application/sidebar/folders/toolbar/menu/search-save` and `search-delete`. A saved search is
 * `search-<id>` below the open library in the tree of `folders`.
 *
 * What the table shows is part of the state `query` of the plugin `references`.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `saved`: saved searches of the open library, as `{id, name, text}`
   * - `results`: `{libraries, items}`, what the latest search in all libraries has found, or null
   * - `revision`: changes when the saved searches have to be loaded again
   */
  static state = bibliograph.declare.state("search", {
    saved: { check: "Array", init: Object.freeze([]) },
    results: { check: "Object", nullable: true },
    revision: { check: "Integer", init: 0 }
  });

  /**
   * `searchMenu`: entries of the menu beside the search field, for other ways to search, with the `section` `scope` or `saved`.
   * Contributions have the entries `id`, `widget` (a `qx.ui.menu.Button`), `section` and `order`
   */
  static points = bibliograph.declare.points("search", ["searchMenu"]);

  /**
   * - `find(text)`: searches in what the table shows, for example in a folder. An empty text ends the search
   * - `findInAll(text)`: searches in all libraries
   * - `save({name, text})`, `remove(id)`: saves or deletes a search of the open library
   * - `reload()`: loads the saved searches again
   */
  static actions = bibliograph.declare.actions("search", { find: {}, findInAll: {}, save: {}, remove: {}, reload: {} });

  /** `savedChanged`: `{library}`, somebody has saved or deleted a search */
  static events = bibliograph.declare.events("search", { savedChanged: { server: "search.saved_changed" } });
}
