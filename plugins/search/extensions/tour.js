/** The chapter "Search" of the tour */
const { annotation, plugins } = bibliograph;

const FIELD = "application/toolbar/end/search";
const PRECISE = "author:nelken year:2000-";

export default class Tour {
  static annotations = { chapters: annotation.contributes(plugins.demo.api.points.chapters) };

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        Search: "Suchen",
        "In the table, and by author or year": "In der Tabelle, und nach Person oder Jahr",
        "Search for “Ehrlich”.": "Suchen Sie nach „Ehrlich“.",
        "Type the name in the search field and press Enter.": "Geben Sie den Namen in das Suchfeld ein und drücken Sie die Eingabetaste.",
        "The search looks into all fields. So it also finds articles about Ehrlich.":
          "Die Suche berücksichtigt alle Felder. Deshalb findet sie auch Aufsätze über Ehrlich.",
        "Now search for “author:nelken year:2000-”.": "Suchen Sie jetzt nach „author:nelken year:2000-“.",
        "With a field and a colon, only this field counts.": "Mit einem Feld und einem Doppelpunkt zählt nur dieses Feld.",
        "You see only what this author has published since 2000. The menu beside the field can save the search.":
          "Sie sehen nur, was diese Person seit 2000 veröffentlicht hat. Mit dem Menü neben dem Feld können Sie die Suche speichern."
      }
    });
  }

  /**
   * @returns {bibliograph.plugins.demo.api.Chapter[]}
   */
  chapters() {
    const { context } = this;
    const { state, actions } = plugins.references.api;
    const searchedFor = word => context.condition([state.query], ({ query }) => (query.search ?? "").toLowerCase().includes(word));
    return [
      {
        id: "search",
        order: 20,
        title: context.tr("Search"),
        description: context.tr("In the table, and by author or year"),
        prepare: () => context.call(actions.show, {}),
        steps: [
          {
            task: context.tr("Search for “Ehrlich”."),
            hint: context.tr("Type the name in the search field and press Enter."),
            target: [FIELD],
            done: searchedFor("ehrlich"),
            show: () => context.call(plugins.search.api.actions.find, "Ehrlich"),
            result: context.tr("The search looks into all fields. So it also finds articles about Ehrlich.")
          },
          {
            task: context.tr("Now search for “author:nelken year:2000-”."),
            hint: context.tr("With a field and a colon, only this field counts."),
            target: [FIELD],
            done: searchedFor("author:nelken"),
            show: () => context.call(plugins.search.api.actions.find, PRECISE),
            result: context.tr("You see only what this author has published since 2000. The menu beside the field can save the search.")
          }
        ]
      }
    ];
  }
}
