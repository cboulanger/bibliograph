/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/workspace/references/list/toolbar/status/zotero` (a short text) and
 * `application/toolbar/library/zotero` with `window`, see {@link bibliograph.plugins.zotero.SyncWindow}. The entry `zotero` in
 * the menu for new libraries has `window` too, see {@link bibliograph.plugins.zotero.ConnectWindow}, and so has
 * `application/toolbar/admin/zotero`, see {@link bibliograph.plugins.zotero.RegistrationWindow}, and
 * `application/toolbar/user/zotero`, see {@link bibliograph.plugins.zotero.AccountWindow}.
 */
@qx.define.Class({ type: "static" })
class api {
  /**
   * `status`: how the open library is connected with Zotero, or null if it does not belong to Zotero. It has the entries
   * `mode` (`copy` or `direct`), `can_edit` and `limit` (why it cannot be changed: `no_key`, `other_user`, `key`, `role` or
   * null), and for a copy `phase` (`download`, `upload`, `files` or null), `done`, `total`,
   * `pending`, `pending_files`, `conflicts`, `problems`, `error` and `synchronized` (seconds since 1970, or null)
   */
  static state = bibliograph.declare.state("zotero", {
    loaded: { check: "Object", nullable: true },
    status: { check: "Object", nullable: true }
  });

  /**
   * - `synchronize()`: synchronizes the open library now
   * - `report({library, status})`: the status of a library has changed
   */
  static actions = bibliograph.declare.actions("zotero", { synchronize: {}, report: {} });

  /**
   * - `status`: `{library, status}`, the status of a library has changed
   * - `answered`: `{id}`, Zotero has answered a request of the user, for example for a key
   */
  static events = bibliograph.declare.events("zotero", {
    status: { server: "zotero.status" },
    answered: { server: "zotero.answered" }
  });
}
