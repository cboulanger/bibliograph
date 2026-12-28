/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/citations`, the button "Cite", with `citations-window`,
 * `citations-bibliography` and `citations-references`; `application/workspace/references/list/toolbar/menu/citations`; and
 * `application/workspace/references/citations`, see {@link bibliograph.plugins.citations.Window}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * `citeMenu`: entries of the menu "Cite" in the toolbar, for what can be done with the selected items as citations.
   * Contributions have the entries `id`, `widget` (a `qx.ui.menu.Button`) and `order`
   */
  static points = bibliograph.declare.points("citations", ["citeMenu"]);
}
