/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/references-tools/graph/window`, see
 * {@link bibliograph.plugins.graph.QueryWindow}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * `queryPages`: other ways to ask the graph, beside SPARQL. Contributions have the entries `id`, `widget`, a
   * `qx.ui.tabview.Page`, and `order`, as those to the parts of the window. Hide the button of the page while it cannot be
   * used. The results appear below all pages
   */
  static points = bibliograph.declare.points("graph", ["queryPages"]);

  /**
   * `ask(text)`: runs a query in SPARQL on the libraries that the user has chosen, and shows it with the results in the window.
   * Returns `{count}`, the number of rows, or throws an error with a message for the user. If the query is wrong, its `code`
   * is "invalid"
   */
  static actions = bibliograph.declare.actions("graph", { ask: {} });
}
