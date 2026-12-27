/**
 * Shows in which parts a record differs from the item, and lets the user choose what to take over.
 *
 * Object IDs below `application/workspace/references/records-compare`: `<kind>-<name>`, the check boxes, for example `field-date`,
 * `creators-creators` or `links-creators`, and those of {@link bibliograph.plugins.records.ChoiceWindow}.
 *
 * @typedef {Record<string, {before: unknown, after: unknown}>} Parts
 * @typedef {{kind: "field"|"creators"|"links", name: string, mine: string, theirs: string,
 *   links: Array<{name: string, pids: string[]}>, is_selected: boolean, parts: Parts}} Difference
 */
@qx.decorator.Class()
class CompareWindow extends bibliograph.plugins.records.ChoiceWindow {
  #grid;

  /**
   * @param {string} database name of the database that is being asked
   */
  constructor(database) {
    const layout = new qx.ui.layout.Grid(12, 8);
    const grid = new qx.ui.container.Composite(layout);
    super(qx.locale.Manager.tr("Compare with %1", database), qx.locale.Manager.tr("Take over"), grid);
    layout.setColumnMaxWidth(1, 160);
    [2, 3].forEach(column => layout.setColumnFlex(column, 1));
    this.#grid = grid;
    this.showMessage([this.tr("Waiting for %1 …", database)]);
  }

  /**
   * @param {{type: string, differences: Difference[]}} comparison
   * @param {{type: string}} item
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {Array<{prefix: string, label: string}>} files authority files, by the beginning of their identifiers
   * @param {boolean} editable whether the user can take something over
   */
  showComparison({ type, differences }, item, schema, files, editable) {
    const { Schema } = bibliograph.plugins.references;
    this.showMessage([
      differences.length ?
        this.tr("Only the differences are listed. Tick what you want to take over.") :
        this.tr("The record says nothing else than the item."),
      type !== item.type && this.tr("The record describes something of the type “%1”.", Schema.label(schema, "types", type))
    ]);
    if (!differences.length) {
      return;
    }
    ["", this.tr("In the library"), this.tr("In the record")].forEach((text, index) =>
      this.#grid.add(new qx.ui.basic.Label(text).set({ font: "bold" }), { row: 0, column: index + 1 })
    );
    differences.forEach((difference, index) => {
      const { kind, name, mine, theirs, links, is_selected: isSelected } = difference;
      const label = name === "creators" ? this.tr("Persons") : Schema.label(schema, "fields", name);
      const box = this.addChoice(`${kind}-${name}`, difference.parts, editable && isSelected);
      box.setEnabled(editable);
      const fileOf = pid => files.find(({ prefix }) => pid.startsWith(prefix))?.label ?? pid;
      const added = links.map(({ name: printed, pids }) => `${printed}: ${pids.map(fileOf).join(", ")}`).join("; ");
      const texts = kind === "links" ? [this.tr("%1: links of names", label), "", added] : [label, mine, theirs];
      this.#grid.add(box, { row: index + 1, column: 0 });
      texts.forEach((text, column) => {
        const cell = new qx.ui.basic.Label(qx.bom.String.escape(String(text))).set({ rich: true, wrap: true, selectable: column > 0 });
        this.#grid.add(column ? cell.set({ width: 200 }) : cell.set({ textColor: "text-muted" }), { row: index + 1, column: column + 1 });
      });
    });
  }
}
