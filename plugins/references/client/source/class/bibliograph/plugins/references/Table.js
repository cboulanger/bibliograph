/**
 * The table of items. Its selection consists of keys, because the position of an item changes.
 *
 * Events:
 *
 * - `select`: keys of the items that the user has selected
 * - `menu`: `{left, top}`, the user wants the context menu of the selection, at this place in the document. If the item under
 *   the pointer was not selected, `select` comes first
 */
@qx.define.Class({
  events: { select: "qx.event.type.Data", menu: "qx.event.type.Data" }
})
class Table extends qx.ui.table.Table {
  /** Original widths of the columns */
  static WIDTHS = ["2*", "3*", 60, "2*", 110, 110];

  /** @type {string[]} */
  #selected = [];

  /** Whether the selection is adapted to the rows, and not changed by the user */
  #adapting = false;

  /**
   * @param {bibliograph.plugins.references.TableModel} model
   */
  constructor(model) {
    super(model, { tableColumnModel: table => new qx.ui.table.columnmodel.Resize(table) });
    this.set({
      showCellFocusIndicator: false,
      statusBarVisible: false,
      decorator: null,
      draggable: true,
      // An empty folder needs the menu too, for example to paste something
      contextMenuFromDataCellsOnly: false
    });
    this.getSelectionModel().setSelectionMode(qx.ui.table.selection.Model.MULTIPLE_INTERVAL_SELECTION);
    const behavior = this.getTableColumnModel().getBehavior();
    Table.WIDTHS.forEach((width, column) => behavior.setWidth(column, width));
    this.getTableColumnModel().setColumnVisible(5, false);

    this.getSelectionModel().addListener("changeSelection", () => this.#notice());
    model.addListener("dataChanged", () => this.#adapt());
    this.addListener("cellContextmenu", event => this.#askForMenu(event));
    this.addListener("dragstart", event => this.#startDrag(event));
    this.addListener("droprequest", event => {
      const { ITEMS } = bibliograph.plugins.references.api;
      if (event.getCurrentType() === ITEMS) {
        event.addData(ITEMS, this.#dragged);
      }
    });
  }

  /** @type {string[]} */
  #dragged = [];

  /**
   * Shows which items are selected. Rows that are not loaded yet follow when they are.
   *
   * @param {string[]} keys
   */
  showSelection(keys) {
    this.#selected = keys;
    this.#adapt();
  }

  /**
   * Where the row of an item is in the page
   *
   * @param {string} key
   * @returns {{left: number, top: number, width: number, height: number}|null} null if it cannot be seen
   */
  getRowArea(key) {
    const scroller = this.getPaneScroller(0);
    const [pane, clipper] = [scroller?.getTablePane(), scroller?.getPaneClipper()].map(widget => widget?.getContentElement().getDomElement());
    const found = this.getTableModel().getLoadedRows().find(({ row }) => row.key === key);
    if (!found || !pane?.offsetWidth) {
      return null;
    }
    const visible = clipper.getBoundingClientRect();
    const height = this.getRowHeight();
    const top = pane.getBoundingClientRect().top + (found.index - scroller.getTablePane().getFirstVisibleRow()) * height;
    const isInside = top >= visible.top - 1 && top + height <= visible.bottom + 1;
    return isInside ? { left: visible.left, top, width: visible.width, height } : null;
  }

  /** Selects the rows of the selected items */
  #adapt() {
    const model = this.getSelectionModel();
    const wanted = this.getTableModel().getLoadedRows().filter(({ row }) => this.#selected.includes(row.key)).map(({ index }) => index);
    const present = [];
    model.iterateSelection(index => present.push(index));
    if (wanted.join() === present.join()) {
      return;
    }
    this.#adapting = true;
    model.setBatchMode(true);
    model.resetSelection();
    wanted.forEach(index => model.addSelectionInterval(index, index));
    model.setBatchMode(false);
    this.#adapting = false;
    if (wanted.length === 1) {
      this.setFocusedCell(this.getFocusedColumn() ?? 0, wanted[0], false);
    }
  }

  /** Tells which items the user has selected */
  #notice() {
    if (this.#adapting) {
      return;
    }
    const keys = [];
    this.getSelectionModel().iterateSelection(index => {
      const key = this.getTableModel().getRowData(index)?.key;
      if (key) {
        keys.push(key);
      }
    });
    if (keys.join() !== this.#selected.join()) {
      this.#selected = keys;
      this.fireDataEvent("select", keys);
    }
  }

  /**
   * The menu is for the selection. An item outside of it becomes the selection
   *
   * @param {qx.ui.table.pane.CellEvent} event
   */
  #askForMenu(event) {
    const row = event.getRow();
    const model = this.getSelectionModel();
    // qooxdoo does the same, but not while a key such as Ctrl is pressed, which is a right click on a Mac
    if (row !== null && !model.isSelectedIndex(row)) {
      model.setSelectionInterval(row, row);
    }
    this.fireDataEvent("menu", { left: event.getDocumentLeft(), top: event.getDocumentTop() });
  }

  /**
   * Drags the selection, or the row under the pointer if it is not selected
   *
   * @param {qx.event.type.Drag} event
   */
  #startDrag(event) {
    const [left, top] = [event.getDocumentLeft(), event.getDocumentTop()];
    // The table has no public method for this
    const row = this.getTablePaneScrollerAtPageX(left)?._getRowForPagePos(left, top);
    const key = typeof row === "number" && row >= 0 ? this.getTableModel().getRowData(row)?.key : null;
    if (!key) {
      event.preventDefault();
      return;
    }
    this.#dragged = this.#selected.includes(key) ? this.#selected : [key];
    event.addType(bibliograph.plugins.references.api.ITEMS);
    event.addAction("move");
    event.addAction("copy");
  }
}
