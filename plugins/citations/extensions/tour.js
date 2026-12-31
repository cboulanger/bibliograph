/** The chapter "Cite" of the tour */
const { annotation, plugins } = bibliograph;

const BOOK = "EHRL1913";
const BUTTON = "application/toolbar/citations";
const WINDOW = "application/workspace/references/citations";

export default class Tour {
  static annotations = { chapters: annotation.contributes(plugins.demo.api.points.chapters) };

  /** @type {string|null} style before the user chooses another one */
  #before = null;

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        Cite: "Zitieren",
        "A bibliography in the style that you need": "Eine Bibliographie in dem Stil, den Sie brauchen",
        "Click on “Cite”.": "Klicken Sie auf „Zitieren“.",
        "The book by Eugen Ehrlich is selected already.": "Das Buch von Eugen Ehrlich ist schon ausgewählt.",
        "This is the entry for the selected item. With several items, you get a whole bibliography.":
          "Das ist der Nachweis für den ausgewählten Eintrag. Mit mehreren Einträgen erhalten Sie eine ganze Bibliographie.",
        "Choose another style.": "Wählen Sie einen anderen Stil.",
        "The entry has changed at once. Bibliograph remembers the style for the next time.":
          "Der Nachweis hat sich sofort geändert. Bibliograph merkt sich den Stil für das nächste Mal."
      }
    });
  }

  /**
   * @returns {bibliograph.plugins.demo.api.Chapter[]}
   */
  chapters() {
    const { context } = this;
    const select = async () => {
      this.#before = null;
      const { actions } = plugins.references.api;
      await context.call(actions.show, { folder: "CLASSICS" });
      await context.call(actions.select, [BOOK]);
    };
    const cite = () => qx.core.Id.getQxObject(`${BUTTON}/citations-window`).execute();
    return [
      {
        id: "citations",
        order: 30,
        title: context.tr("Cite"),
        description: context.tr("A bibliography in the style that you need"),
        examples: [BOOK],
        prepare: select,
        steps: [
          {
            task: context.tr("Click on “Cite”."),
            hint: context.tr("The book by Eugen Ehrlich is selected already."),
            target: [BUTTON, `${BUTTON}/citations-window`],
            done: { appears: WINDOW },
            show: cite,
            look: [WINDOW],
            result: context.tr("This is the entry for the selected item. With several items, you get a whole bibliography.")
          },
          {
            prepare: async () => {
              await select();
              cite();
            },
            task: context.tr("Choose another style."),
            target: [`${WINDOW}/style`],
            done: () => {
              const style = Tour.#style();
              this.#before ??= style;
              return style !== this.#before;
            },
            show: () => {
              const box = qx.core.Id.getQxObject(`${WINDOW}/style`);
              const others = box.getChildren().filter(item => item.getModel() !== Tour.#style());
              box.setSelection([others.find(item => item.getModel().startsWith("chicago")) ?? others[0]]);
            },
            look: [WINDOW],
            result: context.tr("The entry has changed at once. Bibliograph remembers the style for the next time.")
          }
        ]
      }
    ];
  }

  /** @returns {string|null} ID of the style in the window, null while it is not open */
  static #style() {
    return qx.core.Id.getQxObject(`${WINDOW}/style`)?.getSelection()[0]?.getModel() ?? null;
  }
}
