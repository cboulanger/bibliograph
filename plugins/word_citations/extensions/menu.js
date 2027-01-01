/**
 * An entry in the menu "Cite" that opens the instructions for the add-in for Word.
 */
const { annotation, plugins } = bibliograph;

export default class Menu {
  static annotations = { entries: annotation.contributes(plugins.citations.api.points.citeMenu) };

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({ de: { "Citing in Word …": "In Word zitieren …" } });
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  entries() {
    // Relative, because the application can be below a path
    const execute = () => window.open("word/install.html", "_blank", "noopener");
    const widget = new qx.ui.menu.Button(null, null, this.context.command({ label: this.context.tr("Citing in Word …"), execute }));
    return [{ id: "word_citations", widget, order: 90 }];
  }
}
