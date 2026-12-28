/**
 * What the plugin offers to extensions and to plugins that require it. Others use the action `recognizeText` of `references`, which
 * works without this plugin too.
 *
 * **Object IDs** that others may use: `application/workspace/references/editor/attachments/toolbar/ocr`, see
 * {@link bibliograph.plugins.ocr.RecognizeButton}, and below it `dialog`, see {@link bibliograph.plugins.ocr.RecognizeDialog}.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `running`: `{library, attachment, name, job, done, total}`, the recognition that is under way, or null. `done` and `total` are
   *   pages, and `total` is 0 while they are not counted
   */
  static state = bibliograph.declare.state("ocr", { running: { check: "Object", nullable: true } });

  /**
   * - `recognize({library, attachment, name, languages, rebuild, keep_old})`: recognizes the text of an attached PDF. With `rebuild`,
   *   a text that is there already is replaced, with `keep_old`, the old file becomes a further attachment. Returns
   *   `{outcome, attachment}` when the job has ended, with the key of the attachment that has the text. `outcome` is `replaced`,
   *   `added` if somebody else has changed the file in the meantime, so that the result is a further attachment, or `unchanged` if
   *   the PDF has a text already
   * - `cancel()`: stops the recognition
   */
  static actions = bibliograph.declare.actions("ocr", { recognize: {}, cancel: {} });
}
