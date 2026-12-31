/** The chapter "Relations and citations" of the tour */
const { annotation, plugins } = bibliograph;

const EDITOR = "application/workspace/references/editor";
const RELATION = "application/workspace/references/relation";
const CITING = "D2812424";
const CITED = "D6898315";
const OTHER = "D2773591";
const CITES = "http://purl.org/spar/cito/cites";

export default class Tour {
  static annotations = {
    chapters: annotation.contributes(plugins.demo.api.points.chapters),
    noticeChange: annotation.on(plugins.references.api.events.changed)
  };

  /** When the tour asked last whether the item is related to the other one */
  #asked = 0;

  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    this.context = context;
    context.addTranslations({
      de: {
        "Relations and citations": "Beziehungen und Zitate",
        "Who cites whom": "Wer zitiert wen",
        "Open the page “Citing”.": "Öffnen Sie die Seite „Zitiert“.",
        "The selected article is about legal pluralism.": "Der ausgewählte Aufsatz behandelt Rechtspluralismus.",
        "These are the items in the library that the article cites.":
          "Das sind die Einträge in der Bibliothek, die der Aufsatz zitiert.",
        "Click on one of the titles in the list.": "Klicken Sie auf einen der Titel in der Liste.",
        "The cited item is open now. So you can follow citations from one item to the next.":
          "Jetzt ist der zitierte Eintrag geöffnet. So können Sie Zitaten von einem Eintrag zum nächsten folgen.",
        "Open the page “Cited by”.": "Öffnen Sie die Seite „Zitiert von“.",
        "The article from which you came is here. Bibliograph shows each relation from both sides.":
          "Hier steht der Aufsatz, von dem Sie gekommen sind. Bibliograph zeigt jede Beziehung von beiden Seiten.",
        "Relate the item to “The Sociological Concept of Law”.":
          "Setzen Sie den Eintrag mit „The Sociological Concept of Law“ in Beziehung.",
        "Open the page “Relations” and click on “Add relation”. Search for the title, choose the item, and save.":
          "Öffnen Sie die Seite „Beziehungen“ und klicken Sie auf „Beziehung hinzufügen“. Suchen Sie nach dem Titel, wählen Sie den Eintrag aus und speichern Sie.",
        "Citing is only one kind of relation. An item can also discuss, translate or continue another one.":
          "Zitieren ist nur eine Art von Beziehung. Ein Eintrag kann einen anderen auch besprechen, übersetzen oder fortsetzen."
      }
    });
  }

  /**
   * The state `item` does not contain what the user has just saved
   *
   * @param {{items: string[]}} change
   * @returns {Promise<void>|undefined}
   */
  noticeChange({ items }) {
    const { state, actions } = plugins.references.api;
    const isWaiting = Date.now() - this.#asked < 1000;
    return isWaiting && items.includes(this.context.get(state.item)?.key) ? this.context.call(actions.reload, { item: true }) : undefined;
  }

  /**
   * @returns {bibliograph.plugins.demo.api.Chapter[]}
   */
  chapters() {
    const { context } = this;
    const { state, actions } = plugins.references.api;
    const openItem = async (key, page) => {
      await context.call(actions.show, {});
      await context.call(actions.select, [key]);
      await context.call(actions.showPage, page);
    };
    const relate = () => {
      const { key, statements } = context.get(state.item);
      const added = { predicate: CITES, kind: "item", object: OTHER, qualifiers: [] };
      return context.call(actions.edit, { key, parts: { statements: { from: statements, to: [...statements, added] } } });
    };
    return [
      {
        id: "citation_links",
        order: 60,
        title: context.tr("Relations and citations"),
        description: context.tr("Who cites whom"),
        examples: [CITING, CITED],
        prepare: () => openItem(CITING, "main"),
        steps: [
          {
            task: context.tr("Open the page “Citing”."),
            hint: context.tr("The selected article is about legal pluralism."),
            target: [`${EDITOR}/toolbar/citation_links-citing`],
            done: context.condition([state.item, state.page], ({ item, page }) => item?.key === CITING && page === "citation_links-citing"),
            show: () => context.call(actions.showPage, "citation_links-citing"),
            result: context.tr("These are the items in the library that the article cites.")
          },
          {
            prepare: () => openItem(CITING, "citation_links-citing"),
            task: context.tr("Click on one of the titles in the list."),
            target: [`${EDITOR}/citation_links-citing/table`],
            done: context.condition([state.item], ({ item }) => Boolean(item) && item.key !== CITING),
            show: () => context.call(actions.select, [CITED]),
            look: [`${EDITOR}/title`],
            result: context.tr("The cited item is open now. So you can follow citations from one item to the next.")
          },
          {
            prepare: () => openItem(CITED, "citation_links-citing"),
            task: context.tr("Open the page “Cited by”."),
            target: [`${EDITOR}/toolbar/citation_links-cited_by`],
            done: context.condition([state.item, state.page], ({ item, page }) => Boolean(item) && page === "citation_links-cited_by"),
            show: () => context.call(actions.showPage, "citation_links-cited_by"),
            result: context.tr("The article from which you came is here. Bibliograph shows each relation from both sides.")
          },
          {
            prepare: () => openItem(CITED, "citation_links-cited_by"),
            task: context.tr("Relate the item to “The Sociological Concept of Law”."),
            hint: context.tr("Open the page “Relations” and click on “Add relation”. Search for the title, choose the item, and save."),
            target: [`${EDITOR}/toolbar/relations`, `${EDITOR}/relations/add`, `${RELATION}/search`],
            done: () => {
              this.#asked = Date.now();
              return Boolean(context.get(state.item)?.statements?.some(({ object }) => object === OTHER));
            },
            show: relate,
            look: [`${EDITOR}/toolbar/relations`],
            result: context.tr("Citing is only one kind of relation. An item can also discuss, translate or continue another one.")
          }
        ]
      }
    ];
  }
}
