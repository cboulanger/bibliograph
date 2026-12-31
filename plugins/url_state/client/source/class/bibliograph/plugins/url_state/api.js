/**
 * The declarations of the plugin. Other plugins need none of them: they contribute to `bibliograph.api.points.address`.
 */
@qx.define.Class({ type: "static" })
class api {
  /** `changed`: an administrator has chosen other parts of the address */
  static events = bibliograph.declare.events("url_state", { changed: { server: "url_state.changed" } });
}
