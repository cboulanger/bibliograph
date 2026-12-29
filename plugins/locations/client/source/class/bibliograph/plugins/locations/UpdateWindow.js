/**
 * Compares the copies of an item and lets the user choose the values that all of them should have: a column for each copy, a line for
 * each field in which they differ, with the reason for the suggestion, and below what is going to happen.
 *
 * Object IDs: `message`, `copy-<number>` for the heads of the columns, see {@link bibliograph.plugins.locations.CopyHeading},
 * `<field>-<number>` for the values, see {@link bibliograph.plugins.references.ComparedValue}, `<field>-reason`, see
 * {@link bibliograph.plugins.locations.ReasonCell}, `summary`, `cancel`, `update`.
 */
@qx.define.Class({
  events: {
    /** The user wants to update the copies. The data is a {@link bibliograph.plugins.locations.UpdatePlan} */
    update: "qx.event.type.Data"
  }
})
class UpdateWindow extends bibliograph.Window {
  static COLUMN_WIDTH = 230;
  static MAX_WIDTH = 1140;

  #table = new bibliograph.plugins.references.ComparisonTable();
  #content = new qx.ui.container.Composite(new qx.ui.layout.VBox(12));

  /** @type {qx.ui.core.Widget[]} widgets with an object ID that depend on the copies */
  #shown = [];

  /** @type {bibliograph.plugins.locations.UpdatePlan|null} */
  #plan = null;

  /** @type {Array<() => void>} show what the user has decided */
  #updates = [];

  /** @type {(library: string, name: string) => string} */
  #nameOf;

  /** @type {bibliograph.plugins.references.ComparedValue.AuthorityFile[]} */
  #files = [];

  /**
   * @param {(library: string, name: string) => string} nameOf the name of a library that tells it from all others
   */
  constructor(nameOf) {
    super(qx.locale.Manager.tr("Update copies"));
    this.#nameOf = nameOf;
    this.set({ layout: new qx.ui.layout.VBox(12), modal: true, showMinimize: false, contentPadding: 14 });
    this.set({ width: 860, height: 560 });
    this.add(this.getQxObject("message"));
    this.#content.add(this.#table);
    this.#content.add(this.getQxObject("summary"));
    this.add(new qx.ui.container.Scroll(this.#content), { flex: 1 });
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(8, "right"));
    buttons.add(this.getQxObject("cancel"));
    buttons.add(this.getQxObject("update"));
    this.add(buttons);
    this.addListener("appear", () => this.center());
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Escape") {
        this.close();
      }
    });
    this.showMessage(this.tr("Comparing …"));
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true });
  }

  /** @returns {qx.ui.container.Composite} */
  @qx.define.Object()
  summary() {
    const layout = new qx.ui.layout.Grid(12, 6);
    layout.setColumnMaxWidth(0, 220);
    layout.setColumnFlex(1, 1);
    return new qx.ui.container.Composite(layout);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  cancel() {
    const button = new qx.ui.form.Button(this.tr("Cancel"));
    button.addListener("execute", () => this.close());
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  update() {
    const button = new qx.ui.form.Button(this.tr("Update")).set({ appearance: "primary-button", enabled: false });
    button.addListener("execute", () => this.fireDataEvent("update", this.#plan));
    return button;
  }

  /**
   * @param {string} text plain text
   * @param {boolean} [isError]
   */
  showMessage(text, isError = false) {
    this.getQxObject("message").set({ value: qx.bom.String.escape(text.toString()), textColor: isError ? "invalid" : null });
  }

  /**
   * @param {boolean} isBusy whether the copies are being updated
   */
  setBusy(isBusy) {
    this.getQxObject("update").setEnabled(!isBusy && Boolean(this.#plan?.hasChanges()));
    this.#content.setEnabled(!isBusy);
  }

  /**
   * @param {bibliograph.plugins.locations.UpdatePlan.Copies} copies
   * @param {bibliograph.plugins.references.ComparedValue.AuthorityFile[]} files to name the links
   */
  showCopies(copies, files) {
    const { COLUMN_WIDTH, MAX_WIDTH } = bibliograph.plugins.locations.UpdateWindow;
    const { items, rows } = copies;
    this.#shown.forEach(widget => this.removeOwnedQxObject(widget));
    this.#shown = [];
    this.#updates = [];
    this.#files = files;
    this.#plan = new bibliograph.plugins.locations.UpdatePlan(copies);
    this.setWidth(Math.min(MAX_WIDTH, 180 + (items.length + 1) * COLUMN_WIDTH));
    this.showMessage(
      rows.length ?
        this.tr("Click on the values that all copies should have. Values that are linked with an authority file are preferred. Tags, folders, notes and attachments stay as they are.") :
        this.tr("The copies do not differ.")
    );
    const reasons = new qx.ui.basic.Label(this.tr("Suggested because")).set({ font: "bold", padding: [8, 11] });
    this.#table.showHeadings([...items.map((item, index) => this.#createHeading(item, index)), reasons], files);
    rows.forEach(row => this.#addRow(row, items));
    this.#updates.push(() => this.#showSummary(copies));
    this.#update();
  }

  #update() {
    this.#updates.forEach(update => update());
    const plan = this.#plan;
    const count = plan.countChanged();
    this.getQxObject("update").set({
      label: count || !plan.hasChanges() ? this.trn("Update 1 copy", "Update %1 copies", count, count) : this.tr("Save"),
      enabled: plan.hasChanges()
    });
  }

  /**
   * @param {bibliograph.plugins.locations.UpdatePlan.Copy} item
   * @param {number} index
   * @returns {bibliograph.plugins.locations.CopyHeading}
   */
  #createHeading(item, index) {
    const heading = new bibliograph.plugins.locations.CopyHeading(this.#nameOf(item.library, item.library_name), item.label, item.can_edit);
    heading.addListener("update", event => {
      this.#plan.setUpdated(index, event.getData());
      this.#update();
    });
    heading.addListener("all", () => {
      this.#plan.chooseAll(index);
      this.#update();
    });
    this.#name(heading, `copy-${index}`);
    return heading;
  }

  /**
   * @param {bibliograph.plugins.locations.UpdatePlan.Row} row
   * @param {bibliograph.plugins.locations.UpdatePlan.Copy[]} items
   */
  #addRow(row, items) {
    const plan = this.#plan;
    const reason = new bibliograph.plugins.locations.ReasonCell();
    reason.addListener("leave", event => {
      plan.setLeft(row.id, event.getData());
      this.#update();
    });
    this.#name(reason, `${row.name}-reason`);
    this.#table.addRow(row, reason).forEach((cell, index) => {
      if (cell) {
        cell.addListener("choose", () => {
          plan.choose(row.id, index);
          this.#update();
        });
        this.#updates.push(() => cell.showChosen(plan.isChosen(row, index)));
        this.#name(cell, `${row.name}-${index}`);
      }
    });
    this.#updates.push(() => {
      const why = plan.reasonFor(row);
      reason.showReason(this.#describe(why, row, items), {
        isLeft: plan.isLeft(row.id),
        needsChoice: ["changed_twice", "other_entries", "different"].includes(why)
      });
    });
  }

  /**
   * @param {"left"|"own"|bibliograph.plugins.locations.UpdatePlan.Reason} reason
   * @param {bibliograph.plugins.locations.UpdatePlan.Row} row
   * @param {bibliograph.plugins.locations.UpdatePlan.Copy[]} items
   * @returns {string} plain text
   */
  #describe(reason, { values, suggested, newer }, items) {
    const nameOf = index => this.#nameOf(items[index].library, items[index].library_name);
    switch (reason) {
      case "left":
        return this.tr("Stays different").toString();
      case "own":
        return this.tr("Your choice").toString();
      case "linked": {
        const { fileOf } = bibliograph.plugins.references.LinkedName;
        const { pids, persons } = values[suggested];
        const labels = new Set([...pids, ...persons.flatMap(person => person.pids)].map(pid => fileOf(pid, this.#files)));
        const text = this.tr("Linked with %1, in %2", [...labels].join(", "), nameOf(suggested)).toString();
        return newer === null ? text : `${text}. ${this.tr("The text in %1 is newer", nameOf(newer))}`;
      }
      case "newest":
        return this.tr("Changed last, in %1", nameOf(suggested)).toString();
      case "removed":
        return this.tr("Removed last, in %1", nameOf(suggested)).toString();
      case "missing": {
        const empty = values.flatMap(({ exists, text, persons }, index) => (exists && !text && !persons.length ? [nameOf(index)] : []));
        return this.tr("Missing in %1", empty.join(", ")).toString();
      }
      case "complete":
        return this.tr("Most complete").toString();
      case "changed_twice":
        return this.tr("Changed in several copies. Please choose").toString();
      case "other_entries":
        return this.tr("Linked with different entries. Please choose").toString();
      default:
        return this.tr("Different. Please choose").toString();
    }
  }

  /**
   * @param {bibliograph.plugins.locations.UpdatePlan.Copies} copies
   */
  #showSummary({ items, rows }) {
    const box = this.getQxObject("summary");
    box.removeAll().forEach(widget => widget.destroy());
    if (!rows.length) {
      return;
    }
    box.add(new qx.ui.basic.Label(this.tr("What happens")).set({ font: "bold" }), { row: 0, column: 0, colSpan: 2 });
    items.forEach((item, index) => {
      const names = this.#plan.outdatedRows(index).map(row => this.#table.labelOf(row));
      const fields = names.join(", ");
      const text =
        !names.length ? this.tr("Stays as it is.") :
        this.#plan.isUpdated(index) ? this.trn("1 field changes: %2.", "%1 fields change: %2.", names.length, names.length, fields) :
        this.tr("Stays as it is, and stays outdated: %1.", fields);
      const add = (value, column, font) =>
        box.add(new qx.ui.basic.Label(qx.bom.String.escape(value.toString())).set({ rich: true, wrap: true, font }), { row: index + 1, column });
      add(this.#nameOf(item.library, item.library_name), 0, "bold");
      add(text, 1, "default");
    });
  }

  /**
   * @param {qx.ui.core.Widget} widget one that depends on the copies
   * @param {string} id
   */
  #name(widget, id) {
    this.addOwnedQxObject(widget, id);
    this.#shown.push(widget);
  }
}
