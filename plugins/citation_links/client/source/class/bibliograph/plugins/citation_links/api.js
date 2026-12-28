/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/workspace/references/editor/citation_links-citing` and `…/citation_links-cited_by`, see
 * {@link bibliograph.plugins.citation_links.CitationsPage}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * What the user does with the references that were found in the PDF of the item, see `KeptReferences` in
   * `server/bibliograph/extraction_api.py`.
   *
   * - `ticked`: IDs of the references that are ticked in the list "Citing"
   * - `reference`: the reference in the selected row of this list, see `KeptReference`, or null
   */
  static state = bibliograph.declare.state("citation_links", {
    ticked: { check: "Array", init: Object.freeze([]) },
    reference: { check: "Object", nullable: true }
  });

  /**
   * - `reload()`: loads both lists again
   * - `tick(ids)`: the user has ticked these references and no others
   * - `showReference(reference)`: the user has selected a row
   */
  static actions = bibliograph.declare.actions("citation_links", { reload: {}, tick: {}, showReference: {} });

  /**
   * Contributions have the entries `id`, `widget` and `order`, as those to the parts of the window.
   *
   * - `citingButtons`, `citedByButtons`: buttons above the lists "Citing" and "Cited by", for ways to find citations of the item
   *   in the editor. They appear only if the user can change the item
   * - `referenceDetails`: beside the list "Citing", about the state `reference`. It appears only if there is one
   * - `referenceActions`: below the list "Citing", for the state `ticked`. It appears only if the list has references that were
   *   found in PDFs, and if the user can change the item
   */
  static points = bibliograph.declare.points("citation_links", [
    "citingButtons",
    "citedByButtons",
    "referenceDetails",
    "referenceActions"
  ]);
}
