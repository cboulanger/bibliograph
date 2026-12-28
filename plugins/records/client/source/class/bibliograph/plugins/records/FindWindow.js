/**
 * Shows the records that databases have found for an item, and lets the user choose those that describe it.
 *
 * Object IDs below `application/workspace/references/records-find`: `record-<database>-<number>`, the check boxes, and those of
 * {@link bibliograph.plugins.records.ChoiceWindow}.
 *
 * @typedef {bibliograph.plugins.records.RecordsSection.Database} Database
 * @typedef {{address: string, title: string, creators: string, date: string, details: string, is_certain: boolean}} FoundRecord
 */
@qx.decorator.Class()
class FindWindow extends bibliograph.plugins.records.ChoiceWindow {
  /** @type {Map<string, qx.ui.container.Composite>} the records of each database, in the order of the administrator */
  #lists;

  /** @type {string[]} names of the databases that have not answered yet */
  #waiting = [];

  /** @type {string[]} */
  #problems = [];

  #count = 0;

  /**
   * @param {Database[]} databases those that are being asked, in the order in which their records appear
   */
  constructor(databases) {
    const list = new qx.ui.container.Composite(new qx.ui.layout.VBox());
    super(qx.locale.Manager.tr("Find records"), qx.locale.Manager.tr("Add links"), list);
    this.#lists = new Map(databases.map(({ id }) => [id, new qx.ui.container.Composite(new qx.ui.layout.VBox())]));
    this.#lists.forEach(each => list.add(each));
    this.#waiting = databases.map(({ label }) => label);
    this.#update();
  }

  /**
   * @param {Database} database
   * @param {FoundRecord[]} records without those that the item is linked with already
   */
  showFound(database, records) {
    this.#count += records.length;
    records.forEach((record, index) => {
      const box = this.addChoice(`record-${database.id}-${index}`, record.address, record.is_certain);
      const row = new bibliograph.plugins.relations.RelationRow({
        label: record.title || record.address,
        note: [record.creators, record.date, record.details].filter(Boolean).join(" · "),
        open: () => window.open(record.address, "_blank", "noopener"),
        toolTip: this.tr("Open %1", record.address)
      });
      row.addAt(box, 0);
      row.add(new bibliograph.plugins.relations.Badge(database.label));
      this.#lists.get(database.id).add(row);
    });
    this.#finish(database);
  }

  /**
   * @param {Database} database
   * @param {string} problem
   */
  showProblem(database, problem) {
    this.#problems.push(problem);
    this.#finish(database);
  }

  /**
   * @param {Database} database that has answered
   */
  #finish({ label }) {
    this.#waiting.splice(this.#waiting.indexOf(label), 1);
    this.#update();
  }

  /** Tells what has happened so far */
  #update() {
    const isDone = !this.#waiting.length;
    this.showMessage([
      this.#count ?
        this.tr("Tick the records that describe this item. Compare edition and year: an ISBN can stand for several printings.") :
        isDone && this.tr("No other records were found."),
      !isDone && this.tr("Waiting for %1 …", this.#waiting.join(", ")),
      ...this.#problems
    ]);
  }
}
