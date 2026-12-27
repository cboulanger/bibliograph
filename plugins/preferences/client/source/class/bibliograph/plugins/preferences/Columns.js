/**
 * The columns of a table that the user has arranged: which ones are visible, their order and their widths. Works without
 * the table, so that it can be tested.
 *
 * Widths are numbers for a fixed number of pixels, or texts such as "2*" for a share of the space that remains.
 *
 * @typedef {{id: string, visible: boolean, width: number|string}} Column
 */
@qx.decorator.Class({ type: "static" })
class Columns {
  /**
   * The widths after the user has changed some of them. Columns that share the remaining space still do so, in the
   * proportion that the user sees, so the table fits into a window of any size.
   *
   * @param {Array<number|string>} widths before the change
   * @param {Map<number, number>} pixels present widths of the visible columns, by their index
   * @returns {Array<number|string>}
   */
  static measure(widths, pixels) {
    const shares = widths.map(width => (typeof width === "number" ? 0 : parseFloat(width)));
    const sum = numbers => numbers.reduce((total, number) => total + number, 0);
    const visible = [...pixels.keys()].filter(index => shares[index]);
    // Hidden columns keep their proportion to the others
    const factor = sum(visible.map(index => pixels.get(index))) / (sum(visible.map(index => shares[index])) || 1) || 1;
    return widths.map((width, index) => {
      if (typeof width === "number") {
        return pixels.get(index) ?? width;
      }
      return `${Math.max(1, Math.round(pixels.get(index) ?? shares[index] * factor))}*`;
    });
  }

  /**
   * Combines what is stored with the columns that the table has now. New columns follow at the end, unknown ones are left out.
   *
   * @param {unknown} stored
   * @param {Column[]} columns
   * @returns {Column[]}
   */
  static combine(stored, columns) {
    if (!Array.isArray(stored)) {
      return columns;
    }
    const known = new Map(columns.map(column => [column.id, column]));
    const found = [];
    for (const entry of stored) {
      const column = known.get(entry?.id);
      if (column) {
        known.delete(column.id);
        const visible = typeof entry.visible === "boolean" ? entry.visible : column.visible;
        found.push({ id: column.id, visible, width: Columns.#isWidth(entry.width) ? entry.width : column.width });
      }
    }
    const result = [...found, ...known.values()];
    // Without any column, there would be nothing to click on
    return result.some(({ visible }) => visible) ? result : columns;
  }

  /**
   * @param {unknown} width
   * @returns {boolean}
   */
  static #isWidth(width) {
    return typeof width === "number" ? Number.isInteger(width) && width > 0 : /^[1-9][0-9]{0,5}\*$/.test(width);
  }
}
