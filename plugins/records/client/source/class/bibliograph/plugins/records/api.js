/**
 * What the plugin offers to extensions and to plugins that require it. Plugins connect databases on the server, see `ItemSource`
 * in `server/bibliograph/library_api.py`.
 *
 * **Object IDs** that others may use: `application/workspace/references/editor/relations/records`, see
 * {@link bibliograph.plugins.records.RecordsSection}, and while they are open, the windows
 * `application/workspace/references/records-find` and `application/workspace/references/records-compare`. The menu of the table has the
 * entry `records`, and the labels beside the number of items `records`, see {@link bibliograph.plugins.records.SearchStatus}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `searching`: `{library, job, done, total}`, the search for the records of many items that is under way, or null
   */
  static state = bibliograph.declare.state("records", { searching: { check: "Object", nullable: true } });

  /**
   * - `link(keys)`: looks up items of the open library, and links them with their records if these are certain. Returns
   *   `{linked, suggested, missing, present, unsearchable, problems}` when the job has ended. `suggested` has the keys of items
   *   that a user has to look at
   * - `cancel()`: stops the search. Links that were added stay
   */
  static actions = bibliograph.declare.actions("records", { link: {}, cancel: {} });
}
