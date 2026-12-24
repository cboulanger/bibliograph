/**
 * What the plugin offers to extensions and to plugins that require it. What users can enter is described in
 * `server/language.py`.
 *
 * **Object IDs** that others may use: `application/sidebar/search` with `text`, `clear`, `all` and `save`,
 * `application/sidebar/search-saved` with `list` and `delete`, `application/workspace/search-all` with `table` and `summary`.
 *
 * What the table shows is part of the state `query` of the plugin `references`.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.search.api", type: "static" })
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
   * - `find(text)`: searches in what the table shows, for example in a folder. An empty text ends the search
   * - `findInAll(text)`: searches in all libraries
   * - `save({name, text})`, `remove(id)`: saves or deletes a search of the open library
   * - `reload()`: loads the saved searches again
   */
  static actions = bibliograph.declare.actions("search", { find: {}, findInAll: {}, save: {}, remove: {}, reload: {} });

  /** `savedChanged`: `{library}`, somebody has saved or deleted a search */
  static events = bibliograph.declare.events("search", { savedChanged: { server: "search.saved_changed" } });
}
