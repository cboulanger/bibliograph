/**
 * What the plugin offers to extensions and to plugins that require it. Plugins connect services on the server, see
 * `ItemSources` in `server/bibliograph/library_api.py`.
 *
 * **Object IDs** that others may use: `application/toolbar/references-import/sources/window`, and in it `source`, `text`, `search`,
 * `summary`, `table`, `more`, `open` and `import`.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.sources.api", type: "static" })
class api {
  /**
   * - `sources`: services, as `{id, label}`
   * - `found`: `{source, text, total, items}`, the results that the table shows, or null
   * - `selection`: the selected results
   * - `busy`: whether a search or an import is under way
   */
  static state = bibliograph.declare.state("sources", {
    sources: { check: "Array", init: Object.freeze([]) },
    found: { check: "Object", nullable: true },
    selection: { check: "Array", init: Object.freeze([]) },
    busy: { check: "Boolean", init: false }
  });

  /**
   * - `search({source, text})`: searches in a service, and shows the results
   * - `more()`: adds the next results to the table
   * - `select(items)`: notes which results are selected
   * - `import(items)`: adds results to the open library, in the folder that is shown. Returns `{keys, problems}`
   */
  static actions = bibliograph.declare.actions("sources", { search: {}, more: {}, select: {}, import: {} });
}
