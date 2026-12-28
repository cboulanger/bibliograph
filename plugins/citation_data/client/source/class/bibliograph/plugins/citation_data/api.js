/**
 * What the plugin offers to extensions and to plugins that require it. Plugins connect services on the server, see
 * `CitationSources` in `server/bibliograph/citation_api.py`.
 *
 * **Object IDs** that others may use: `application/workspace/references/list/toolbar/menu/citation_data/window`, see
 * {@link bibliograph.plugins.citation_data.Window}, and `application/workspace/references/editor/citation_links-citing/citation_data`
 * and `…/citation_links-cited_by/citation_data`, which open it too.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `sources`: services, as `{id, label}`
   * - `found`: `{library, links, present, unknown, citing_elsewhere, cited_elsewhere, problems}`, the answer that the window
   *   shows, or null, see `Found` in the server part of the plugin
   * - `progress`: what is being done at the moment, or an empty string
   */
  static state = bibliograph.declare.state("citation_data", {
    sources: { check: "Array", init: Object.freeze([]) },
    found: { check: "Object", nullable: true },
    progress: { check: "String", init: "" }
  });

  /**
   * - `find({source, items})`: asks a service what items of the open library cite, and what cites them. The state `found` has
   *   the result
   * - `add(links)`: adds some of the `links` in `found` to the items, as relations. Returns `{added, problems}`
   */
  static actions = bibliograph.declare.actions("citation_data", { find: {}, add: {} });
}
