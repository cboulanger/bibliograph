/* global qxl */
/**
 * Tells users about a library. The widgets are in `LibraryInfo.xml`: `type`, `page`, `owner`, `projects`, `right`, `items`, `files`,
 * `names` and `close`.
 */
@qx.define.Class()
class LibraryInfo extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.references.markup.LibraryInfo;

  /**
   * @param {object} info
   * @param {string} info.name
   * @param {string} info.owner name of the user to whom it belongs, or empty
   * @param {string[]} info.projects names of the user's projects with this library
   * @param {"view"|"edit"|"manage"} info.right
   * @param {string} info.system name of the other system that the library belongs to, or empty
   * @param {string} info.web_page its address in that system, or empty
   * @param {number} info.items
   * @param {boolean} info.can_edit whether that system allows changes
   * @param {boolean} info.can_add_files
   * @param {boolean} info.has_identifiers whether names can be linked
   */
  constructor(info) {
    super();
    const { system } = info;
    this.getQxObject("window").setCaption(this.tr("Info about “%1”", info.name));
    const rights = {
      view: this.tr("You can read the library"),
      edit: this.tr("You can read and change the library"),
      manage: this.tr("You can read, change and manage the library")
    };
    const isRefused = info.right !== "view" && !info.can_edit;
    const texts = {
      type: system || "Bibliograph",
      page: info.web_page,
      owner: info.owner,
      projects: info.projects.join(", "),
      right: isRefused ? this.tr("You can only read the library, because %1 allows no changes", system) : rights[info.right],
      items: info.items.toLocaleString(qx.locale.Manager.getInstance().getLanguage()),
      files: info.can_add_files ? this.tr("Can be attached to items") : this.tr("Cannot be attached to items"),
      names: info.has_identifiers ? this.tr("Can be linked with authority files") : this.tr("Cannot be linked with authority files")
    };
    for (const [id, text] of Object.entries(texts)) {
      const value = bibliograph.api.toHtml(String(text));
      this.getQxObject(id).set({ value, visibility: value ? "visible" : "excluded" });
    }
  }
}
