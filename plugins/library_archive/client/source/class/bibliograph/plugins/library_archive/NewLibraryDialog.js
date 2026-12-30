/* global qxl */
/**
 * Asks how to call the library that is created from an archive. The widgets are in `NewLibraryDialog.xml`. The values are
 * `{name, id, project}`; `project` is empty if the library belongs to none.
 */
@qx.define.Class()
class NewLibraryDialog extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.library_archive.markup.NewLibraryDialog;

  /**
   * @param {object} archive
   * @param {string} archive.library_name name of the library in the archive
   * @param {string} archive.created time of the export
   * @param {number} archive.items with notes and attachments
   * @param {number} archive.files
   * @param {Array<{id: string, name: string}>} archive.projects all projects
   * @param {string} [problem] why the last attempt has failed
   */
  constructor(archive, problem = "") {
    super();
    const language = qx.locale.Manager.getInstance().getLanguage();
    const time = new Date(archive.created);
    const date = Number.isNaN(time.getTime()) ? "–" : time.toLocaleDateString(language, { dateStyle: "medium" });
    const text = this.tr(
      "The archive is of %1. Items, notes and attachments: %2, files: %3.",
      date,
      archive.items.toLocaleString(language),
      archive.files.toLocaleString(language)
    );
    this.getQxObject("content").setValue(text);
    if (problem) {
      this.getQxObject("problem").set({ value: bibliograph.api.toHtml(problem), visibility: "visible" });
    }
    const project = this.getQxObject("project");
    project.add(new qx.ui.form.ListItem(this.tr("None"), null, ""));
    archive.projects.forEach(({ id, name }) => project.add(new qx.ui.form.ListItem(name, null, id)));
  }

  /**
   * @param {string} text
   */
  checkId(text) {
    if (!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(text)) {
      throw new qx.core.ValidationError("Validation Error", this.tr("Only lower-case letters, digits, “-” and “_”"));
    }
  }
}
