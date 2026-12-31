/** The chapter "Merge duplicates" of the tour */
const { annotation, plugins } = bibliograph;

const EDITOR = "application/workspace/references/editor";
const PAGE = `${EDITOR}/duplicates`;
const WINDOW = `${PAGE}/merge/window`;
const ITEMS = ["D1668964", "DUPL1988"];

export default class Tour {
  static annotations = { chapters: annotation.contributes(plugins.demo.api.points.chapters) };

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        "Merge duplicates": "Dubletten zusammenführen",
        "Compare items side by side, also across libraries":
          "Einträge nebeneinander vergleichen, auch über Bibliotheken hinweg",
        "Open “Duplicates” below the library.": "Öffnen Sie „Dubletten“ unter der Bibliothek.",
        "The table shows all items that seem to be in the library twice.":
          "Die Tabelle zeigt alle Einträge, die offenbar doppelt in der Bibliothek sind.",
        "Select “Legal Pluralism” from 1988, and open the page “Duplicates”.":
          "Wählen Sie „Legal Pluralism“ von 1988 aus und öffnen Sie die Seite „Dubletten“.",
        "The other versions of the item are here, with the reason why they could be the same. Those in your other libraries are included.":
          "Hier stehen die anderen Fassungen des Eintrags, mit dem Grund, warum es dieselben sein könnten. Auch die in Ihren anderen Bibliotheken sind dabei.",
        "Click on “Compare and merge …”.": "Klicken Sie auf „Vergleichen und zusammenführen …“.",
        "The versions are side by side. Where they differ, you choose what stays. Bibliograph has already made a proposal.":
          "Die Fassungen stehen nebeneinander. Wo sie sich unterscheiden, wählen Sie, was bleibt. Bibliograph hat schon einen Vorschlag gemacht.",
        "Click on “Merge”.": "Klicken Sie auf „Zusammenführen“.",
        "There is only one item now. It has the notes, files and folders of both. The other one is in the trash.":
          "Jetzt gibt es nur noch einen Eintrag. Er hat die Notizen, Dateien und Ordner von beiden. Der andere ist im Papierkorb.",
        "Take it back with “Undo”.": "Machen Sie es mit „Rückgängig“ wieder rückgängig.",
        "Both items are there again. So you can try merging without any risk.":
          "Beide Einträge sind wieder da. Sie können das Zusammenführen also ohne Risiko ausprobieren."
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
    const openList = () => context.call(actions.show, { among: "duplicates" });
    const select = async () => {
      await openList();
      await context.call(actions.select, [ITEMS[0]]);
      await context.call(actions.showPage, "duplicates");
    };
    const compare = async () => {
      await select();
      await click(`${PAGE}/merge`);
    };
    const isSelected = () => ITEMS.includes(context.get(state.item)?.key);
    return [
      {
        id: "duplicates",
        order: 70,
        title: context.tr("Merge duplicates"),
        description: context.tr("Compare items side by side, also across libraries"),
        examples: ITEMS,
        prepare: async () => {
          await context.call(actions.show, {});
          await context.call(actions.showPage, "main");
        },
        steps: [
          {
            task: context.tr("Open “Duplicates” below the library."),
            target: ({ project, library }) => [`application/sidebar/folders/projects/${project}/tree/${library}/duplicates`],
            done: context.condition([state.query], ({ query }) => query.among === "duplicates"),
            show: openList,
            result: context.tr("The table shows all items that seem to be in the library twice.")
          },
          {
            prepare: openList,
            task: context.tr("Select “Legal Pluralism” from 1988, and open the page “Duplicates”."),
            target: () => (isSelected() ? [`${EDITOR}/toolbar/duplicates`] : [plugins.references.api.getRowArea(ITEMS[0])]),
            done: context.condition([state.item, state.page], ({ item, page }) => ITEMS.includes(item?.key) && page === "duplicates"),
            show: select,
            result: context.tr("The other versions of the item are here, with the reason why they could be the same. Those in your other libraries are included.")
          },
          {
            prepare: select,
            task: context.tr("Click on “Compare and merge …”."),
            target: [`${PAGE}/merge`],
            done: { appears: WINDOW },
            show: () => click(`${PAGE}/merge`),
            look: [WINDOW],
            result: context.tr("The versions are side by side. Where they differ, you choose what stays. Bibliograph has already made a proposal.")
          },
          {
            prepare: compare,
            task: context.tr("Click on “Merge”."),
            target: [`${WINDOW}/merge`],
            done: { appears: `${PAGE}/merged/undo` },
            show: () => click(`${WINDOW}/merge`),
            look: [`${PAGE}/merged`],
            result: context.tr("There is only one item now. It has the notes, files and folders of both. The other one is in the trash.")
          },
          {
            prepare: async () => {
              await compare();
              await click(`${WINDOW}/merge`);
            },
            task: context.tr("Take it back with “Undo”."),
            target: [`${PAGE}/merged/undo`],
            done: () => isVisible(`${PAGE}/merged`) && !isVisible(`${PAGE}/merged/undo`),
            show: () => click(`${PAGE}/merged/undo`),
            look: [`${PAGE}/merged`],
            result: context.tr("Both items are there again. So you can try merging without any risk.")
          }
        ]
      }
    ];
  }
}
