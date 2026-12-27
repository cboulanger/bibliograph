/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/references-import/text_import/window`, see
 * {@link bibliograph.plugins.text_import.Window}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `found`: `{items, problems}`, the references that the window shows, or null. The items are new ones in the words of the
   *   server, see `ItemChange` in `server/bibliograph/library_api.py`
   * - `progress`: what is being done at the moment, or an empty string
   */
  static state = bibliograph.declare.state("text_import", {
    found: { check: "Object", nullable: true },
    progress: { check: "String", init: "" }
  });

  /**
   * - `read({text})` or `read({file, pages})`: finds the references in a text or in a PDF, a `File`. `pages` is a text such as
   *   "12-15", or empty for all. The state `found` has the result
   * - `import(items)`: adds references to the open library, in the folder that is shown. Returns `{keys, problems}`
   */
  static actions = bibliograph.declare.actions("text_import", { read: {}, import: {} });
}
