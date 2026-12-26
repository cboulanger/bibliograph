/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/workspace/references/editor/relations`, see
 * {@link bibliograph.plugins.relations.RelationsPage}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * `buttons`: buttons beside "Add relation", for other ways to change the relations of the item in the editor. Contributions
   * have the entries `id`, `widget` and `order`, as those to the parts of the window. The buttons are visible only if the user
   * can change the item. Save with the action `edit` of `references`
   */
  static points = bibliograph.declare.points("relations", ["buttons"]);
}
