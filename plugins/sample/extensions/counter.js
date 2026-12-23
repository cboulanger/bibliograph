/**
 * Sample extension: shows the number of notes in the status bar.
 *
 * Extensions are not compiled. They reach the application through the global variables `qx` and `bibliograph`, and list
 * their annotations in a table.
 */
const { annotation, api, plugins } = bibliograph;

export default class Counter {
  static annotations = {
    createLabel: annotation.contributes(api.points.statusbar),
    showNumber: annotation.observe(plugins.sample.api.state.notes)
  };

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({ de: { "Notes: %1": "Notizen: %1" } });
  }

  /**
   * @returns {Array<{id: string, widget: qx.ui.basic.Label}>}
   */
  createLabel() {
    this.label = new qx.ui.basic.Label();
    return [{ id: "sample-counter", widget: this.label }];
  }

  /**
   * @param {{notes: Array<{text: string}>}} state
   */
  showNumber({ notes }) {
    this.label.setValue(this.context.tr("Notes: %1", String(notes.length)));
  }
}
