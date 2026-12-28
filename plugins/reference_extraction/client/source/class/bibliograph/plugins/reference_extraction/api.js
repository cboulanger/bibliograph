/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use, below `application/workspace/references/editor/citation_links-citing`: `reference_extraction`, see
 * {@link bibliograph.plugins.reference_extraction.ExtractButton}, and `reference_extraction-details` and
 * `reference_extraction-actions`, see {@link bibliograph.plugins.reference_extraction.Details} and
 * {@link bibliograph.plugins.reference_extraction.Actions}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `services`: `{id, label, description}` of the services that the user can use for the open library
   * - `running`: `{library, item, title, job, done, total}`, the extraction that is under way, or null. `job` is empty until the
   *   server has checked the PDF, `total` is 0 if it is unknown
   * - `revision`: changes when the services have to be loaded again
   */
  static state = bibliograph.declare.state("reference_extraction", {
    services: { check: "Array", init: Object.freeze([]) },
    running: { check: "Object", nullable: true },
    revision: { check: "Integer", init: 0 }
  });

  /**
   * - `extract({service, attachment})` or `extract({service, file})`: finds the references in a PDF of the item in the editor,
   *   an attachment by its key or a `File`. Returns `{found, new, left_out, problems}` when the job has ended. The list "Citing"
   *   shows the references
   * - `cancel()`: stops the extraction
   * - `add(ids)`: adds references to the library, in the folder that is shown, and relates the item to them. Returns
   *   `{items, relations, problems}`
   * - `decide({reference, key, is_same})`: says whether a reference is the similar item with this key
   * - `remove(ids)`: takes references out of the list
   * - `reload()`: asks for the services again
   */
  static actions = bibliograph.declare.actions("reference_extraction", {
    extract: {},
    cancel: {},
    add: {},
    decide: {},
    remove: {},
    reload: {}
  });

  /**
   * - `changed`: `{library, item}`, the references of an item have changed
   * - `servicesChanged`: there are other services than before
   * - `libraryCreated`: administrators can open one more library
   */
  static events = bibliograph.declare.events("reference_extraction", {
    changed: { server: "reference_extraction.changed" },
    servicesChanged: { server: "reference_extraction.services_changed" },
    libraryCreated: { server: "reference_extraction.library_created" }
  });
}
