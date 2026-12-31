/** The chapter "Names and authority files" of the tour */
const { annotation, plugins } = bibliograph;

const BOOK = "EHRL1913";
const PERSON = "application/workspace/references/editor/main/creators";
const WINDOW = "application/workspace/references/authorities";

export default class Tour {
  static annotations = { chapters: annotation.contributes(plugins.demo.api.points.chapters) };

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        "Names and authority files": "Namen und Normdateien",
        "Link persons with the GND, ORCID or Wikidata": "Personen mit GND, ORCID oder Wikidata verknüpfen",
        "Click on “…” beside “Ehrlich, Eugen”.": "Klicken Sie auf „…“ neben „Ehrlich, Eugen“.",
        "Journals, publishers and places have this button too.": "Auch Zeitschriften, Verlage und Orte haben diesen Knopf.",
        "Here you search in authority files, such as ORCID for researchers. There, each person has an entry with a number of their own.":
          "Hier suchen Sie in Normdateien, zum Beispiel in ORCID für Forschende. Dort hat jede Person einen Eintrag mit einer eigenen Nummer.",
        "Choose “GND” in the list, and click on “Link” beside the right entry.": "Wählen Sie „GND“ in der Liste und klicken Sie auf „Verknüpfen“ neben dem richtigen Eintrag.",
        "Dates of life and professions help you to decide.": "Lebensdaten und Berufe helfen bei der Entscheidung.",
        "A name can have several links, for example to the GND and to Wikidata. The first one decides which name is shown.":
          "Ein Name kann mehrere Verknüpfungen haben, zum Beispiel zur GND und zu Wikidata. Die erste bestimmt, welcher Name angezeigt wird.",
        "Click on “Save”.": "Klicken Sie auf „Speichern“.",
        "The person is linked now. All items with the same link belong together, however the name is printed in them.":
          "Die Person ist jetzt verknüpft. Alle Einträge mit derselben Verknüpfung gehören zusammen, wie auch immer der Name darin gedruckt ist."
      }
    });
  }

  /**
   * @returns {bibliograph.plugins.demo.api.Chapter[]}
   */
  chapters() {
    const { context } = this;
    const { state, actions } = plugins.references.api;
    const { click } = plugins.demo.api;
    const select = async () => {
      await context.call(actions.show, { folder: "CLASSICS" });
      await context.call(actions.select, [BOOK]);
      await context.call(actions.showPage, "main");
    };
    const openWindow = () => click(`${PERSON}/links-0`);
    const link = async () => {
      const box = qx.core.Id.getQxObject(`${WINDOW}/source`);
      box.setSelection(box.getChildren().filter(item => item.getModel() === "gnd"));
      await click(`${WINDOW}/found-0/add`);
    };
    return [
      {
        id: "gnd",
        order: 50,
        title: context.tr("Names and authority files"),
        description: context.tr("Link persons with the GND, ORCID or Wikidata"),
        examples: [BOOK],
        prepare: select,
        steps: [
          {
            task: context.tr("Click on “…” beside “Ehrlich, Eugen”."),
            hint: context.tr("Journals, publishers and places have this button too."),
            target: [`${PERSON}/links-0`],
            done: { appears: WINDOW },
            show: openWindow,
            look: [WINDOW],
            result: context.tr("Here you search in authority files, such as ORCID for researchers. There, each person has an entry with a number of their own.")
          },
          {
            prepare: async () => {
              await select();
              await openWindow();
            },
            task: context.tr("Choose “GND” in the list, and click on “Link” beside the right entry."),
            hint: context.tr("Dates of life and professions help you to decide."),
            target: [`${WINDOW}/source`, `${WINDOW}/found-0`],
            done: { appears: `${WINDOW}/linked-0` },
            show: link,
            look: [`${WINDOW}/linked-0`],
            result: context.tr("A name can have several links, for example to the GND and to Wikidata. The first one decides which name is shown.")
          },
          {
            prepare: async () => {
              await select();
              await openWindow();
              await link();
            },
            task: context.tr("Click on “Save”."),
            target: [`${WINDOW}/save`],
            done: context.condition([state.item], ({ item }) => item?.key === BOOK && item.creators.some(({ pids }) => pids?.length)),
            show: () => click(`${WINDOW}/save`),
            look: [`${PERSON}/linked-0`],
            result: context.tr("The person is linked now. All items with the same link belong together, however the name is printed in them.")
          }
        ]
      }
    ];
  }
}
