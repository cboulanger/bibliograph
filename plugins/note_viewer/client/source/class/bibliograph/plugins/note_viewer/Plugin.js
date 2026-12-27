/** The client side: shows notes in the editor of `references`. */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  /**
   * @returns {bibliograph.plugins.references.ChildView.Viewer[]}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.viewers)
  viewers() {
    // Before the editors, so that notes are only shown at first
    return [
      {
        id: "note_viewer",
        label: this.tr("View"),
        kind: "note",
        order: -10,
        accepts: () => true,
        create: () => new bibliograph.plugins.note_viewer.NoteView()
      }
    ];
  }
}
