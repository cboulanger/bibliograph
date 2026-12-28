/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/workspace/references/editor/citation_links-citing` and `…/citation_links-cited_by`, see
 * {@link bibliograph.plugins.citation_links.CitationsPage}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * `citingButtons`, `citedByButtons`: buttons above the lists "Citing" and "Cited by", for ways to find citations of the item
   * in the editor. Contributions have the entries `id`, `widget` and `order`, as those to the parts of the window
   */
  static points = bibliograph.declare.points("citation_links", ["citingButtons", "citedByButtons"]);
}
