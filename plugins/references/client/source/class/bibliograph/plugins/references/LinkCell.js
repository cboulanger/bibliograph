/**
 * Shows a cell in the color of a link if a click leads somewhere.
 */
@qx.decorator.Class()
class LinkCell extends qx.ui.table.cellrenderer.Default {
  #isLink;

  /**
   * @param {(row: number, column: number) => boolean} isLink
   */
  constructor(isLink) {
    super();
    this.#isLink = isLink;
  }

  /**
   * @param {{row: number, col: number}} cellInfo
   * @returns {string}
   */
  _getCellStyle(cellInfo) {
    const color = qx.theme.manager.Color.getInstance().resolve("link");
    const isLink = !cellInfo.selected && this.#isLink(cellInfo.row, cellInfo.col);
    return `${super._getCellStyle(cellInfo) ?? ""}${isLink ? `;color:${color};cursor:pointer` : ""}`;
  }
}
