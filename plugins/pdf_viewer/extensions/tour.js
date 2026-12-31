/** The chapter "Read a PDF" of the tour */
const { annotation, plugins } = bibliograph;

const BOOK = "EHRL1913";
const EDITOR = "application/workspace/references/editor";
const BUTTON = `${EDITOR}/toolbar/attachments`;
const LIST = `${EDITOR}/attachments/list`;
const VIEW = `${EDITOR}/attachments/viewer/pdf_viewer`;

export default class Tour {
  static annotations = { chapters: annotation.contributes(plugins.demo.api.points.chapters) };

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        "Read a PDF": "Eine PDF-Datei lesen",
        "Attached files, beside the item or in a window": "Angehängte Dateien, beim Eintrag oder in einem Fenster",
        "Open the page “Attachments”.": "Öffnen Sie die Seite „Anhänge“.",
        "Files belong to their item. You can also drag them here from your computer.":
          "Dateien gehören zu ihrem Eintrag. Sie können sie auch von Ihrem Computer hierher ziehen.",
        "Click on the file in the list.": "Klicken Sie auf die Datei in der Liste.",
        "The PDF is shown at once. The buttons above it turn the pages and change the size.":
          "Die PDF-Datei wird sofort angezeigt. Mit den Knöpfen darüber blättern Sie und ändern die Größe.",
        "Move the page to a window of its own.": "Verschieben Sie die Seite in ein eigenes Fenster.",
        "Click on the small sign beside “Attachments”.": "Klicken Sie auf das kleine Zeichen neben „Anhänge“.",
        "You can put this window beside the application, or on a second screen. When you close it, the page returns.":
          "Sie können dieses Fenster neben die Anwendung oder auf einen zweiten Bildschirm legen. Wenn Sie es schließen, kehrt die Seite zurück."
      }
    });
  }

  /**
   * @returns {bibliograph.plugins.demo.api.Chapter[]}
   */
  chapters() {
    const { context } = this;
    const { state, actions } = plugins.references.api;
    const { click, isVisible } = plugins.demo.api;
    const select = async page => {
      await context.call(actions.show, { folder: "CLASSICS" });
      await context.call(actions.select, [BOOK]);
      await context.call(actions.showPage, page);
    };
    const openFile = async () => {
      const deadline = Date.now() + plugins.demo.api.CLICK_TIME;
      while (!isVisible(`${LIST}/item-0`) && Date.now() < deadline) {
        await new Promise(resolve => window.setTimeout(resolve, 50));
      }
      qx.core.Id.getQxObject(LIST).setSelection([qx.core.Id.getQxObject(`${LIST}/item-0`)]);
    };
    return [
      {
        id: "pdf_viewer",
        order: 80,
        title: context.tr("Read a PDF"),
        description: context.tr("Attached files, beside the item or in a window"),
        examples: [BOOK],
        prepare: () => select("main"),
        steps: [
          {
            task: context.tr("Open the page “Attachments”."),
            target: [BUTTON],
            done: context.condition([state.item, state.page], ({ item, page }) => item?.key === BOOK && page === "attachments"),
            show: () => context.call(actions.showPage, "attachments"),
            result: context.tr("Files belong to their item. You can also drag them here from your computer.")
          },
          {
            prepare: () => select("attachments"),
            task: context.tr("Click on the file in the list."),
            target: [`${LIST}/item-0`],
            done: { appears: `${VIEW}/canvas` },
            show: openFile,
            look: [`${VIEW}/toolbar/fit-page`],
            result: context.tr("The PDF is shown at once. The buttons above it turn the pages and change the size.")
          },
          {
            prepare: async () => {
              await select("attachments");
              await openFile();
            },
            task: context.tr("Move the page to a window of its own."),
            hint: context.tr("Click on the small sign beside “Attachments”."),
            target: [`${BUTTON}/detach`],
            done: () => qx.core.Id.getQxObject(BUTTON).isDetached(),
            show: () => click(`${BUTTON}/detach`),
            result: context.tr("You can put this window beside the application, or on a second screen. When you close it, the page returns.")
          }
        ]
      }
    ];
  }
}
