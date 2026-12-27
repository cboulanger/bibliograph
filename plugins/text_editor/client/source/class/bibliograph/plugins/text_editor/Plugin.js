/** The client side: shows and edits attached text files in the editor of `references`. */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  /**
   * @returns {bibliograph.plugins.references.ChildView.Viewer[]}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.viewers)
  viewers() {
    return [
      {
        id: "text_editor",
        label: this.tr("Text"),
        kind: "attachment",
        isEditor: true,
        accepts: child => bibliograph.plugins.text_editor.TextFile.isText(child.getFileName()),
        create: () => new bibliograph.plugins.text_editor.TextView()
      }
    ];
  }
}
