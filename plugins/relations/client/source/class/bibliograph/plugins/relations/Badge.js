/** The short name of the vocabulary that a relation comes from, such as `CiTO`. It stays in the background. */
@qx.decorator.Class()
class Badge extends qx.ui.form.Tag {
  /**
   * @param {string} acronym empty if the vocabulary is not known. Nothing is visible then
   */
  constructor(acronym) {
    super(acronym);
    this.set({ textColor: "text-muted", alignY: "middle", allowGrowY: false });
    this.setAcronym(acronym);
  }

  /**
   * @param {string} acronym
   */
  setAcronym(acronym) {
    this.set({ label: acronym, visibility: acronym ? "visible" : "excluded" });
  }
}
