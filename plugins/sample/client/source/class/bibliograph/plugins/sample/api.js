/**
 * What the sample plugin offers to its extensions and to plugins that require it.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.sample.api", type: "static" })
class api {
  /**
   * State of the plugin.
   *
   * - `revision`: a number that changes when the notes have to be loaded again
   * - `notes`: the notes of the open library, as `{id, author, text}`
   */
  static state = bibliograph.declare.state("sample", {
    revision: { check: "Integer", init: 0 },
    notes: { check: "Array", init: [] }
  });

  /** `addNote(text)` adds a note to the open library, `reload()` loads the notes again */
  static actions = bibliograph.declare.actions("sample", { addNote: {}, reload: {} });

  /** `noteAdded`: `{library, text}`, somebody has added a note */
  static events = bibliograph.declare.events("sample", { noteAdded: { server: "sample.note_added" } });
}
