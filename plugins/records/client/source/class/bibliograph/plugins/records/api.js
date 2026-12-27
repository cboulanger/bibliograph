/**
 * What the plugin offers to extensions and to plugins that require it. Plugins connect databases on the server, see `ItemSource`
 * in `server/bibliograph/library_api.py`.
 *
 * **Object IDs** that others may use: `application/workspace/references/editor/relations/records`, see
 * {@link bibliograph.plugins.records.RecordsSection}, and while they are open, the windows
 * `application/workspace/references/records-find` and `application/workspace/references/records-compare`.
 */
@qx.decorator.Class({ type: "static" })
class api {}
