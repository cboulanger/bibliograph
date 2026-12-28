/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/end/manual` is the button, and `window` below it the window, see
 * {@link bibliograph.plugins.manual.ManualWindow}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `open({page, anchor})`: opens the manual. `page` is the path of a file in the repository, such as
   *   `docs/user-manual/searching.md` or `plugins/manual/README.md`, and `anchor` that of a heading, as at GitHub. Without a page, it
   *   shows the one that was open last
   */
  static actions = bibliograph.declare.actions("manual", { open: {} });
}
