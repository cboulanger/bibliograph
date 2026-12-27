/** The client side: shows attached PDF files in the editor of `references`. */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  /**
   * @returns {bibliograph.plugins.references.ChildView.Viewer[]}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.viewers)
  viewers() {
    return [
      {
        id: "pdf_viewer",
        label: this.tr("PDF"),
        kind: "attachment",
        accepts: child => child.getFileName().toLowerCase().endsWith(".pdf"),
        create: () => new bibliograph.plugins.pdf_viewer.PdfView()
      }
    ];
  }
}
