/**
 * The ready-made queries. Usual prefixes, such as `dcterms:`, are known to the server.
 */
@qx.decorator.Class({ type: "static" })
class Examples {
  /** Stands for a person if the selected item has none with a link */
  static PERSON = "https://d-nb.info/gnd/118540238";

  /**
   * @returns {Array<{id: string, label: string}>}
   */
  static list() {
    return [
      { id: "works", label: qx.locale.Manager.tr("Works of a person") },
      { id: "about", label: qx.locale.Manager.tr("Works by and about a person") },
      { id: "citing", label: qx.locale.Manager.tr("Who cites a person?") },
      { id: "printed", label: qx.locale.Manager.tr("Printed names of a person") },
      { id: "coauthors", label: qx.locale.Manager.tr("Who has published together?") },
      { id: "born", label: qx.locale.Manager.tr("Authors born before 1900") },
      { id: "professions", label: qx.locale.Manager.tr("Professions of the authors") },
      { id: "cited", label: qx.locale.Manager.tr("What is cited most often?") },
      { id: "linkable", label: qx.locale.Manager.tr("Names that could be linked") }
    ];
  }

  /**
   * @param {string} id
   * @param {string|undefined} person identifier of a person
   * @returns {string} the query
   */
  static get(id, person) {
    const who = `?person owl:sameAs? <${person ?? Examples.PERSON}> .`;
    const name = qx.locale.Manager.tr("The address stands for the person. Every linked entry can be used.");
    const about = `# ${name}\n`;
    const { [id]: query } = {
      works: `${about}SELECT ?item ?date ?role WHERE {
  ${who}
  VALUES ?role { dcterms:creator bibo:editor bibo:translator dcterms:contributor }
  ?item ?role ?person .
  OPTIONAL { ?item dcterms:issued ?date }
} ORDER BY ?date`,
      about: `${about}SELECT ?item ?relation WHERE {
  ${who}
  ?item ?relation ?person .
} ORDER BY ?relation`,
      citing: `${about}SELECT ?citing (COUNT(DISTINCT ?item) AS ?items) WHERE {
  ${who}
  ?work dcterms:creator ?person .
  ?item cito:cites ?work ; dcterms:creator ?citing .
} GROUP BY ?citing ORDER BY DESC(?items)`,
      printed: `${about}SELECT ?printed (COUNT(DISTINCT ?item) AS ?items) WHERE {
  ${who}
  ?item ?role ?person {| schema:name ?printed |} .
} GROUP BY ?printed ORDER BY DESC(?items)`,
      coauthors: `SELECT ?first ?second (COUNT(DISTINCT ?item) AS ?items) WHERE {
  ?item dcterms:creator ?first , ?second .
  FILTER(isIRI(?first) && isIRI(?second) && STR(?first) < STR(?second))
} GROUP BY ?first ?second ORDER BY DESC(?items) LIMIT 100`,
      born: `SELECT ?person (MIN(STR(?date)) AS ?born) (COUNT(DISTINCT ?item) AS ?items) WHERE {
  ?item dcterms:creator ?person .
  ?person schema:birthDate ?date .
  FILTER(STR(?date) < "1900")
} GROUP BY ?person ORDER BY ?born`,
      professions: `SELECT ?profession (COUNT(DISTINCT ?person) AS ?persons) WHERE {
  ?item dcterms:creator ?person .
  ?person schema:hasOccupation ?profession .
} GROUP BY ?profession ORDER BY DESC(?persons)`,
      cited: `SELECT ?work (COUNT(DISTINCT ?item) AS ?items) WHERE {
  ?item cito:cites ?work .
} GROUP BY ?work ORDER BY DESC(?items) LIMIT 100`,
      linkable: `# ${qx.locale.Manager.tr("An authority file says that these entries are the same, but no name is linked with both.")}
SELECT DISTINCT ?one ?other WHERE {
  ?one skos:exactMatch ?other .
  ?other a ?type .
  FILTER(STR(?one) < STR(?other) || NOT EXISTS { ?other skos:exactMatch ?one })
}`
    };
    return `${query}\n`;
  }
}
