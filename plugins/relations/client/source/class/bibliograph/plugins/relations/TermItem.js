/** An entry in the list of a {@link bibliograph.plugins.relations.TermField}, with the vocabulary at the right */
@qx.decorator.Class()
class TermItem extends qx.ui.form.ListItem {
  /**
   * @param {bibliograph.plugins.relations.Vocabulary.OfferedTerm} term
   */
  constructor(term) {
    super(term.label, null, term);
    this.setToolTipText(term.short);
    // The label takes all the space, so that the badge is at the right
    this.getChildControl("label").setAllowGrowX(true);
    this._add(new bibliograph.plugins.relations.Badge(term.acronym));
  }
}
