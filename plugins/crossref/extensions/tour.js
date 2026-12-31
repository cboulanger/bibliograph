/** The chapter "Get items from databases" of the tour */
const { annotation, plugins } = bibliograph;

const IMPORT = "application/toolbar/references-import";
const WINDOW = `${IMPORT}/sources/window`;
const WORDS = "Ehrlich living law";

export default class Tour {
  static annotations = { 
    chapters: annotation.contributes(plugins.demo.api.points.chapters),
    countAdded: annotation.on(plugins.references.api.events.changed)
   };

  /** How often something was added while the window was open */
  #added = 0;

  /** @type {number|null} the same when the last task began */
  #before = null;

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        "Get items from databases": "Einträge aus Datenbanken holen",
        "Search in Crossref and add what you find": "In Crossref suchen und Gefundenes hinzufügen",
        "Click on “Import”.": "Klicken Sie auf „Import“.",
        "The menu beside it has other ways, for example for files.":
          "Das Menü daneben hat weitere Wege, zum Beispiel für Dateien.",
        "Here you search in databases and library catalogues. The list on the left has all of them.":
          "Hier suchen Sie in Datenbanken und Bibliothekskatalogen. Die Liste links enthält alle.",
        "Choose “Crossref”, and search for “Ehrlich living law”.":
          "Wählen Sie „Crossref“ und suchen Sie nach „Ehrlich living law“.",
        "Crossref knows most publications that have a DOI. If you have the DOI of a publication, you can enter it instead.":
          "Crossref kennt die meisten Publikationen mit einer DOI. Wenn Sie die DOI einer Publikation haben, können Sie auch diese eingeben.",
        "Select a result, and click on “Add to the library”.":
          "Wählen Sie ein Ergebnis aus und klicken Sie auf „Zur Bibliothek hinzufügen“.",
        "The item is in your library now, with all that Crossref knows about it. You did not have to type anything.":
          "Der Eintrag ist jetzt in Ihrer Bibliothek, mit allem, was Crossref darüber weiß. Sie mussten nichts abtippen."
      }
    });
  }

  /** @param {{items: string[]}} change */
  countAdded({ items }) {
    if (items.length && plugins.demo.api.isVisible(WINDOW)) {
      this.#added++;
    }
  }

  /**
   * @returns {bibliograph.plugins.demo.api.Chapter[]}
   */
  chapters() {
    const { context } = this;
    const { state, actions } = plugins.sources.api;
    const { click, isVisible } = plugins.demo.api;
    const openWindow = async () => {
      if (!isVisible(WINDOW)) {
        await click(IMPORT);
      }
    };
    const search = async () => {
      const box = qx.core.Id.getQxObject(`${WINDOW}/source`);
      box.setSelection(box.getChildren().filter(item => item.getModel() === "crossref"));
      qx.core.Id.getQxObject(`${WINDOW}/text`).setValue(WORDS);
      await context.call(actions.search, { source: "crossref", text: WORDS });
    };
    return [
      {
        id: "crossref",
        order: 40,
        title: context.tr("Get items from databases"),
        description: context.tr("Search in Crossref and add what you find"),
        prepare: () => {
          this.#before = null;
          return context.call(plugins.references.api.actions.show, {});
        },
        steps: [
          {
            task: context.tr("Click on “Import”."),
            hint: context.tr("The menu beside it has other ways, for example for files."),
            target: [IMPORT],
            done: { appears: WINDOW },
            show: openWindow,
            look: [WINDOW],
            result: context.tr("Here you search in databases and library catalogues. The list on the left has all of them.")
          },
          {
            prepare: openWindow,
            task: context.tr("Choose “Crossref”, and search for “Ehrlich living law”."),
            target: [`${WINDOW}/text`],
            done: context.condition([state.found], ({ found }) => found?.source === "crossref" && found.items.length > 0),
            show: search,
            look: [WINDOW],
            result: context.tr("Crossref knows most publications that have a DOI. If you have the DOI of a publication, you can enter it instead.")
          },
          {
            prepare: async () => {
              await openWindow();
              await search();
            },
            task: context.tr("Select a result, and click on “Add to the library”."),
            target: () => [`${WINDOW}/${context.get(state.selection).length ? "import" : "table"}`],
            done: () => {
              // It is asked for the first time when the task appears
              this.#before ??= this.#added;
              return this.#added > this.#before;
            },
            show: async () => {
              qx.core.Id.getQxObject(`${WINDOW}/table`).getSelectionModel().setSelectionInterval(0, 0);
              await context.call(actions.import, context.get(state.selection));
              this.#added++; // The event about it comes after the window was closed
              qx.core.Id.getQxObject(WINDOW).close();
            },
            result: context.tr("The item is in your library now, with all that Crossref knows about it. You did not have to type anything.")
          }
        ]
      }
    ];
  }
}
