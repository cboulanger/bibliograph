/**
 * Compares items and lets the user choose what remains: a column for each item, a line for each part in which they differ, and below
 * what is going to happen.
 *
 * Object IDs: `message`, `item-<number>` for the heads of the columns, see {@link bibliograph.plugins.duplicates.ItemHeading},
 * `<row>-<number>` for the values, for example `title-0`, see {@link bibliograph.plugins.duplicates.ValueCell}, `summary`, `cancel`, `merge`.
 */
@qx.define.Class({
  events: {
    /** The user wants to merge. The data is a {@link bibliograph.plugins.duplicates.MergePlan} */
    merge: "qx.event.type.Data"
  }
})
class MergeWindow extends bibliograph.Window {
  static COLUMN_WIDTH = 210;
  static MAX_WIDTH = 1100;

  #table = new qx.ui.container.Composite();
  #content = new qx.ui.container.Composite(new qx.ui.layout.VBox(12));

  /** @type {qx.ui.core.Widget[]} widgets with an object ID that depend on the items */
  #shown = [];

  /** @type {bibliograph.plugins.duplicates.MergePlan|null} */
  #plan = null;

  /** @type {Array<() => void>} show what the user has decided */
  #updates = [];

  /**
   * @param {number} count of the items
   * @param {(library: string, name: string) => string} nameOf the name of a library that tells it from all others
   */
  constructor(count, nameOf) {
    super(qx.locale.Manager.tr("Merge %1 items", count));
    const { COLUMN_WIDTH, MAX_WIDTH } = bibliograph.plugins.duplicates.MergeWindow;
    this.nameOf = nameOf;
    this.set({ layout: new qx.ui.layout.VBox(12), modal: true, showMinimize: false, contentPadding: 14 });
    this.set({ width: Math.min(MAX_WIDTH, 180 + count * COLUMN_WIDTH), height: 560 });
    this.add(this.getQxObject("message"));
    this.#content.add(this.#table);
    this.#content.add(this.getQxObject("summary"));
    this.add(new qx.ui.container.Scroll(this.#content), { flex: 1 });
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(8, "right"));
    buttons.add(this.getQxObject("cancel"));
    buttons.add(this.getQxObject("merge"));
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
  merge() {
    const button = new qx.ui.form.Button(this.tr("Merge")).set({ appearance: "primary-button", enabled: false });
    button.addListener("execute", () => this.fireDataEvent("merge", this.#plan));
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
   * @param {boolean} isBusy whether the items are being merged
   */
  setBusy(isBusy) {
    this.getQxObject("merge").setEnabled(!isBusy);
    this.#content.setEnabled(!isBusy);
  }

  /**
   * @param {bibliograph.plugins.duplicates.MergePlan.Comparison} comparison
   */
  showComparison(comparison) {
    this.#shown.forEach(widget => this.removeOwnedQxObject(widget));
    this.#shown = [];
    this.#updates = [];
    this.#table.removeAll().forEach(widget => widget.destroy());
    this.#plan = new bibliograph.plugins.duplicates.MergePlan(comparison);
    const layout = new qx.ui.layout.Grid(0, 0);
    layout.setColumnMaxWidth(0, 150);
    comparison.items.forEach((item, index) => {
      layout.setColumnFlex(index + 1, 1);
      layout.setColumnMinWidth(index + 1, 150);
    });
    this.#table.setLayout(layout);
    this.showMessage(
      comparison.rows.length ?
        this.tr("Click on the values that you want to keep. Everything else is the same.") :
        this.tr("The items do not differ.")
    );
    this.#addCell(new qx.ui.core.Spacer(), 0, 0, "background-header");
    comparison.items.forEach((item, index) => this.#addHeading(comparison.items, item, index));
    comparison.rows.forEach((row, number) => this.#addRow(row, number + 1, comparison.items));
    this.#updates.push(() => this.#showSummary(comparison));
    this.#update();
    this.getQxObject("merge").setEnabled(true);
  }

  #update() {
    this.#updates.forEach(update => update());
  }

  /**
   * @param {bibliograph.plugins.duplicates.MergePlan.Item[]} items
   * @param {bibliograph.plugins.duplicates.MergePlan.Item} item
   * @param {number} index
   */
  #addHeading(items, item, index) {
    const plan = this.#plan;
    const { library, can_edit: canEdit } = item;
    const heading = new bibliograph.plugins.duplicates.ItemHeading(this.nameOf(library, item.library_name), item.label, {
      canEdit,
      canKeep: canEdit && items.filter(each => each.library === library).length > 1,
      canTake: canEdit && library !== items[0].library
    });
    heading.addListener("keep", () => {
      plan.keep(index);
      this.#update();
    });
    heading.addListener("take", event => {
      plan.setTakesOver(library, event.getData());
      this.#update();
    });
    this.#updates.push(() => heading.showDecision(plan.isKept(index), plan.takesOver(library)));
    this.#name(heading, `item-${index}`);
    this.#addCell(heading, 0, index + 1, "background-header");
  }

  /**
   * @param {bibliograph.plugins.duplicates.MergePlan.Row} row
   * @param {number} number
   * @param {bibliograph.plugins.duplicates.MergePlan.Item[]} items
   */
  #addRow(row, number, items) {
    const plan = this.#plan;
    const label = this.#labelOf(row);
    this.#addCell(new qx.ui.basic.Label(qx.bom.String.escape(label)).set({ rich: true, wrap: true, textColor: "text-muted", padding: [8, 11] }), number, 0);
    row.values.forEach((value, index) => {
      if (!value.can_choose) {
        this.#addCell(new qx.ui.core.Spacer(), number, index + 1);
        return;
      }
      const cell = new bibliograph.plugins.duplicates.ValueCell(this.#textOf(value), label);
      cell.addListener("choose", () => {
        plan.choose(row.id, index);
        this.#update();
      });
      this.#updates.push(() => cell.showChosen(plan.isChosen(row, index)));
      this.#name(cell, `${row.name}-${index}`);
      this.#addCell(cell, number, index + 1);
    });
  }

  /**
   * @param {qx.ui.core.LayoutItem} widget
   * @param {number} row
   * @param {number} column
   * @param {string|null} [color]
   */
  #addCell(widget, row, column, color = null) {
    const cell = new qx.ui.container.Composite(new qx.ui.layout.VBox()).set({ decorator: "border-bottom", backgroundColor: color });
    cell.add(widget, { flex: 1 });
    this.#table.add(cell, { row, column });
  }

  /**
   * @param {bibliograph.plugins.duplicates.MergePlan.Row} row
   * @returns {string}
   */
  #labelOf({ name, labels }) {
    const known = { type: this.tr("Type"), creators: this.tr("Persons") };
    return (known[name] ?? bibliograph.api.localize(labels)).toString();
  }

  /**
   * @param {bibliograph.plugins.duplicates.MergePlan.Value} value
   * @returns {string}
   */
  #textOf({ text, labels, persons }) {
    if (persons.length) {
      return persons
        .map(({ name, role }) => {
          const label = bibliograph.api.localize(role);
          return label ? `${name} (${label})` : name;
        })
        .join("; ");
    }
    return bibliograph.api.localize(labels) || text;
  }

  /**
   * @param {bibliograph.plugins.duplicates.MergePlan.Comparison} comparison
   */
  #showSummary({ items }) {
    const box = this.getQxObject("summary");
    box.removeAll().forEach(widget => widget.destroy());
    let row = 0;
    const add = (name, texts) => {
      box.add(new qx.ui.basic.Label(qx.bom.String.escape(name.toString())).set({ rich: true, wrap: true, font: "bold" }), { row, column: 0 });
      texts.filter(Boolean).forEach(({ text, isWarning }) => {
        box.add(new qx.ui.basic.Label(qx.bom.String.escape(text)).set({ rich: true, wrap: true, textColor: isWarning ? "invalid" : null }), { row: row++, column: 1 });
      });
    };
    box.add(new qx.ui.basic.Label(this.tr("What happens")).set({ font: "bold" }), { row: row++, column: 0, colSpan: 2 });
    const libraries = this.#plan.getLibraries();
    const nameOf = library => this.nameOf(library, items.find(each => each.library === library).library_name);
    for (const library of libraries) {
      const outcome = this.#plan.describe(library);
      const lost = outcome.lost.map(each => this.#labelOf(each)).join(", ");
      add(nameOf(library), [
        { text: this.#describe(outcome) },
        lost && { text: this.tr("These values have no field there: %1", lost).toString(), isWarning: true }
      ]);
    }
    if (libraries.length > 1) {
      const silent = libraries.filter(library => !items.find(each => each.library === library).can_relate).map(nameOf);
      const texts = [
        this.tr("All %1 items that remain are related to each other: “is the same as”.", this.#plan.countRemaining()),
        silent.length && this.tr("This cannot be noted in: %1", silent.join(", "))
      ];
      add(this.tr("Relations"), [{ text: texts.filter(Boolean).join(" ") }]);
    }
  }

  /**
   * @param {bibliograph.plugins.duplicates.MergePlan.Outcome} outcome
   * @returns {string}
   */
  #describe({ canEdit, trashed, folders, tags, notes, attachments, changes, takesOver }) {
    if (!canEdit) {
      return this.tr("Nothing changes, because you cannot change this library.").toString();
    }
    const parts = [
      folders && this.trn("1 folder", "%1 folders", folders, folders),
      tags && this.trn("1 tag", "%1 tags", tags, tags),
      notes && this.trn("1 note", "%1 notes", notes, notes),
      attachments && this.trn("1 attachment", "%1 attachments", attachments, attachments)
    ].filter(Boolean);
    return [
      trashed > 0 && this.trn("1 item goes into the trash.", "%1 items go into the trash.", trashed, trashed),
      parts.length > 0 && this.tr("What belongs to it moves to the item that you keep: %1.", parts.join(", ")),
      !trashed && this.tr("The item stays, with its own folders, tags, notes and attachments."),
      changes > 0 ? this.trn("1 field changes.", "%1 fields change.", changes, changes) :
      takesOver ? this.tr("No field changes.") :
      this.tr("It keeps its own values.")
    ]
      .filter(Boolean)
      .join(" ");
  }

  /**
   * @param {qx.ui.core.Widget} widget one that depends on the items
   * @param {string} id
   */
  #name(widget, id) {
    this.addOwnedQxObject(widget, id);
    this.#shown.push(widget);
  }
}
