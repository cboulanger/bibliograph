/** The chapter "Find your way" of the tour */
const { annotation, plugins } = bibliograph;

const FOLDER = "CLASSICS";
const BOOK = "EHRL1913";

export default class Tour {
  static annotations = { chapters: annotation.contributes(plugins.demo.api.points.chapters) };

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        "Find your way": "Sich zurechtfinden",
        "Projects, folders, items and their notes": "Projekte, Ordner, Einträge und ihre Notizen",
        "Open the folder “Classics and their reception”.": "Öffnen Sie den Ordner „Classics and their reception“.",
        "A click on a folder shows its items in the table.": "Ein Klick auf einen Ordner zeigt seine Einträge in der Tabelle.",
        "The table now shows only the items in this folder. An item can be in several folders.":
          "Die Tabelle zeigt jetzt nur die Einträge in diesem Ordner. Ein Eintrag kann in mehreren Ordnern sein.",
        "Select “Grundlegung der Soziologie des Rechts” by Eugen Ehrlich.":
          "Wählen Sie „Grundlegung der Soziologie des Rechts“ von Eugen Ehrlich aus.",
        "The form below shows the item. You can change every field, and it is saved when you leave it.":
          "Das Formular darunter zeigt den Eintrag. Sie können jedes Feld ändern. Es wird gespeichert, wenn Sie es verlassen.",
        "Open the page “Notes” of this item.": "Öffnen Sie die Seite „Notizen“ dieses Eintrags.",
        "The pages at the lower edge show everything that belongs to an item.":
          "Die Seiten am unteren Rand zeigen alles, was zu einem Eintrag gehört.",
        "This item has one note. Notes and files belong to their item and move with it.":
          "Dieser Eintrag hat eine Notiz. Notizen und Dateien gehören zu ihrem Eintrag und bleiben immer bei ihm."
      }
    });
  }

  /**
   * @returns {bibliograph.plugins.demo.api.Chapter[]}
   */
  chapters() {
    const { context } = this;
    const { state, actions, getRowArea } = plugins.references.api;
    const openFolder = () => context.call(actions.show, { folder: FOLDER });
    const selectBook = async () => {
      await openFolder();
      await context.call(actions.select, [BOOK]);
    };
    return [
      {
        id: "folders",
        order: 10,
        title: context.tr("Find your way"),
        description: context.tr("Projects, folders, items and their notes"),
        examples: [BOOK],
        prepare: async () => {
          await context.call(actions.show, {});
          await context.call(actions.showPage, "main");
        },
        steps: [
          {
            task: context.tr("Open the folder “Classics and their reception”."),
            hint: context.tr("A click on a folder shows its items in the table."),
            target: ({ project, library }) => [`application/sidebar/folders/projects/${project}/tree/${library}/${FOLDER}`],
            done: context.condition([state.query], ({ query }) => query.folder === FOLDER),
            show: openFolder,
            result: context.tr("The table now shows only the items in this folder. An item can be in several folders.")
          },
          {
            prepare: openFolder,
            task: context.tr("Select “Grundlegung der Soziologie des Rechts” by Eugen Ehrlich."),
            target: () => [getRowArea(BOOK)],
            done: context.condition([state.item], ({ item }) => item?.key === BOOK),
            show: () => context.call(actions.select, [BOOK]),
            result: context.tr("The form below shows the item. You can change every field, and it is saved when you leave it.")
          },
          {
            prepare: selectBook,
            task: context.tr("Open the page “Notes” of this item."),
            hint: context.tr("The pages at the lower edge show everything that belongs to an item."),
            target: ["application/workspace/references/editor/toolbar/notes"],
            done: context.condition([state.item, state.page], ({ item, page }) => item?.key === BOOK && page === "notes"),
            show: () => context.call(actions.showPage, "notes"),
            result: context.tr("This item has one note. Notes and files belong to their item and move with it.")
          }
        ]
      }
    ];
  }
}
