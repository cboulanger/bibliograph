/**
 * A chapter of the tour with a single step. `plugin.toml` names `demo` as an optional dependency, and says that this file is
 * loaded only while `demo` runs. So it can use `plugins.demo.api` without asking.
 */
const { annotation, plugins } = bibliograph;

export default class Tour {
  static annotations = { chapters: annotation.contributes(plugins.demo.api.points.chapters) };

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        "Sample notes": "Beispielnotizen",
        "What plugin authors can start from": "Womit Plugins beginnen können",
        "Click on “Add note”.": "Klicken Sie auf „Notiz hinzufügen“.",
        "This dialog comes from an XML file.": "Dieser Dialog kommt aus einer XML-Datei."
      }
    });
  }

  /**
   * @returns {bibliograph.plugins.demo.api.Chapter[]}
   */
  chapters() {
    const button = "application/toolbar/sample-add";
    return [
      {
        id: "sample",
        order: 900,
        title: this.context.tr("Sample notes"),
        description: this.context.tr("What plugin authors can start from"),
        steps: [
          {
            task: this.context.tr("Click on “Add note”."),
            target: [button],
            done: { appears: "application/workspace/sample/note/window" },
            show: () => qx.core.Id.getQxObject(button).execute(),
            result: this.context.tr("This dialog comes from an XML file.")
          }
        ]
      }
    ];
  }
}
