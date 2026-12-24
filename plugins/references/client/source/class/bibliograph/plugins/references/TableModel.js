/* global AbortController */
/**
 * Rows of the table. Only those near the visible part are loaded. The IDs of the columns are the sort keys of the server.
 *
 * @ignore(AbortController)
 */
@qx.decorator.Class({ name: "bibliograph.plugins.references.TableModel" })
class TableModel extends qx.ui.table.model.Remote {
  /** @type {AbortController|null} of the request for rows */
  #rows = null;

  /** @type {AbortController|null} of the request for the number of rows */
  #count = null;

  /** @type {Map<string, number>} versions of all items that were loaded, by key */
  #versions = new Map();

  #find;
  #report;

  /**
   * @param {object} options
   * @param {Record<string, string>} options.columns labels by ID
   * @param {(page: Record<string, unknown>, options: {signal: AbortSignal}) =>
   *   Promise<{total: number, items: Array<{key: string, version: number}>}>} options.find loads items. The page has the
   *   entries `sort`, `descending`, `offset` and `limit`
   * @param {(error: Error) => void} options.report
   */
  constructor({ columns, find, report }) {
    super();
    this.#find = find;
    this.#report = report;
    this.setColumns(Object.values(columns), Object.keys(columns));
    this.setSortColumnIndexWithoutSortingData(0);
  }

  /**
   * The version of an item that the user has seen in the table
   *
   * @param {string} key
   * @returns {number|undefined}
   */
  getVersion(key) {
    return this.#versions.get(key);
  }

  /**
   * The rows that are loaded
   *
   * @returns {Array<{index: number, row: {key: string}}>}
   */
  getLoadedRows() {
    const rows = [];
    for (let index = 0; index < this._rowCount; index++) {
      const block = this._rowBlockCache[Math.floor(index / this.getBlockSize())];
      if (!block) {
        index += this.getBlockSize() - 1;
        continue;
      }
      const row = block.rowDataArr[index % this.getBlockSize()];
      if (row) {
        rows.push({ index, row });
      }
    }
    return rows;
  }

  /** @override */
  sortByColumn(index, ascending) {
    super.sortByColumn(index, ascending);
    this.reloadData();
  }

  /** @override */
  async _loadRowCount() {
    this.#count?.abort();
    const { signal } = (this.#count = new AbortController());
    let total = 0;
    try {
      ({ total } = await this.#find({ limit: 1 }, { signal }));
    } catch (error) {
      if (!signal.aborted) {
        this.#report(error);
      }
    }
    if (!signal.aborted) {
      this._onRowCountLoaded(total);
    }
  }

  /** @override */
  async _loadRowData(first, last) {
    const { signal } = (this.#rows = new AbortController());
    let items = null;
    try {
      const sort = this.getColumnId(this.getSortColumnIndex());
      const page = { sort, descending: !this.isSortAscending(), offset: first, limit: last - first + 1 };
      ({ items } = await this.#find(page, { signal }));
      items.forEach(({ key, version }) => this.#versions.set(key, version));
    } catch (error) {
      if (!signal.aborted) {
        this.#report(error);
      }
    }
    if (!signal.aborted) {
      this._onRowDataLoaded(items);
    }
  }

  /** @override */
  _cancelCurrentRequest() {
    this.#rows?.abort();
    return true;
  }

  destruct() {
    this.#rows?.abort();
    this.#count?.abort();
  }
}
