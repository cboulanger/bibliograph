/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `orcid` in the tabs of the window with the settings of the user, and below it `form`, see
 * {@link bibliograph.plugins.orcid.AccountForm}.
 */
@qx.define.Class({ type: "static" })
class api {
  /**
   * `changed`: ORCID has answered the user, or an administrator has changed the registration of this server
   */
  static events = bibliograph.declare.events("orcid", { changed: { server: "orcid.changed" } });
}
