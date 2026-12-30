/* global qxl */
/**
 * Lets the user enter and delete the catalogues with an item, and its call numbers there. The other widgets are in
 * `HoldingsDialog.xml`. {@link #edit} returns the entries, or null.
 *
 * Object IDs: `add`, `problem`, `cancel`, `save`, and `row-<number>` for each entry, see
 * {@link bibliograph.plugins.references.HoldingRow}. The number stays the same when another entry is deleted.
 */
@qx.define.Class()
class HoldingsDialog extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.references.markup.HoldingsDialog;

  /** @type {bibliograph.plugins.references.HoldingRow[]} */
  #rows = [];

  /** Counts the rows that were ever added */
  #count = 0;

  #linker;

  /**
   * @param {bibliograph.plugins.references.Holdings.Holding[]} holdings
   * @param {bibliograph.plugins.references.Editor.Linker} linker
   */
  constructor(holdings, linker) {
    super();
    this.#linker = linker;
    holdings.forEach(holding => this.#add(holding));
    if (!holdings.length) {
      this.addRow();
    }
  }

  /** Adds an empty row */
  addRow() {
    const row = this.#add({ name: "", pid: null, callNumber: "", statement: null });
    if (this.getWidget().isVisible()) {
      row.getQxObject("name").focus();
    }
  }

  /**
   * @param {bibliograph.plugins.references.Holdings.Holding} holding
   * @returns {bibliograph.plugins.references.HoldingRow}
   */
  #add(holding) {
    const row = new bibliograph.plugins.references.HoldingRow(holding, this.#linker);
    this.#rows.push(row);
    this.addOwnedQxObject(row, `row-${this.#count++}`);
    this.getQxObject("rows").add(row);
    row.addListener("remove", () => {
      this.#rows = this.#rows.filter(other => other !== row);
      this.getQxObject("rows").remove(row);
      this.removeOwnedQxObject(row);
      row.destroy();
    });
    return row;
  }

  /**
   * Empty rows do not count, but a call number needs a catalogue
   *
   * @returns {Promise<boolean>}
   */
  async validate() {
    const problem = this.#rows.find(row => !row.getHolding().name && row.getHolding().callNumber);
    this.getQxObject("problem").set({
      value: problem ? this.tr("Please enter the catalog for the call number “%1”.", qx.bom.String.escape(problem.getHolding().callNumber)) : "",
      visibility: problem ? "visible" : "excluded"
    });
    problem?.getQxObject("name").focus();
    return !problem;
  }

  /** @returns {bibliograph.plugins.references.Holdings.Holding[]} */
  getValues() {
    return this.#rows.map(row => row.getHolding()).filter(({ name }) => name);
  }

  /** The entries come from the constructor */
  setValues() {}
}
