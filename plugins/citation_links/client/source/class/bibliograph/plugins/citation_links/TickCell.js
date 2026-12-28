/**
 * Shows whether a row is ticked. Rows with `undefined` cannot be ticked and stay empty.
 */
@qx.decorator.Class()
class TickCell extends qx.ui.table.cellrenderer.Default {
  static ICONS = { true: "@BootstrapIcons/check-square-fill", false: "@BootstrapIcons/square" };

  /**
   * @param {{value: boolean|undefined}} cellInfo
   * @returns {string}
   */
  _getContentHtml({ value }) {
    if (typeof value !== "boolean") {
      return "";
    }
    const code = qx.util.ResourceManager.getInstance().fromFontUriToCharCode(bibliograph.plugins.citation_links.TickCell.ICONS[value]);
    const font = qx.theme.manager.Font.getInstance().resolve("BootstrapIcons").getFamily()[0];
    return `<span role="checkbox" aria-checked="${value}" style="font-family:${font}">&#${code};</span>`;
  }

  /**
   * @param {object} cellInfo
   * @returns {string}
   */
  _getCellStyle(cellInfo) {
    return `${super._getCellStyle(cellInfo) ?? ""};text-align:center;cursor:pointer`;
  }
}
