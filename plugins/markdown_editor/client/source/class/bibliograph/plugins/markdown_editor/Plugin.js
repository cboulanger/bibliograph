/* global qxl */
/** The client side: edits notes in the editor of `references`. */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  /**
   * @returns {bibliograph.plugins.references.ChildView.Viewer[]}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.viewers)
  viewers() {
    return [
      {
        id: "markdown_editor",
        label: this.tr("Markdown"),
        kind: "note",
        order: 10,
        isEditor: true,
        accepts: child => this.#accepts(child),
        create: () => new bibliograph.plugins.markdown_editor.NoteEditor()
      }
    ];
  }

  /**
   * @param {bibliograph.plugins.references.Child} child
   * @returns {boolean|string}
   */
  #accepts(child) {
    if (!child.isEditable()) {
      return false;
    }
    // Saving would delete what Markdown does not have
    return qxl.mdeditor.Html.isLossless(child.getNote()) || this.tr("This note has a format that Markdown does not have, such as a table or colors.").toString();
  }
}
