/**
 * Remembers the sizes of panes and the columns of tables. It applies the stored values once to each widget, so that a
 * change in one window does not move anything in another.
 *
 * @typedef {{id: string, widget: qx.ui.splitpane.Pane|qx.ui.table.Table, widths?: Array<number|string>}} Contribution
 */
@qx.decorator.Class({ events: { change: "qx.event.type.Data" } })
class Layout extends qx.core.Object {
  /** @type {Map<Contribution, {apply: (value: unknown) => void, stop: () => void}>} */
  #parts = new Map();

  /** @type {Record<string, unknown>|null} what is stored, by the IDs of the contributions. Null until it is known */
  #values = null;

  /**
   * @param {Contribution[]} contributions
   */
  show(contributions) {
    this.#parts.forEach(({ stop }, contribution) => {
      if (!contributions.includes(contribution)) {
        this.#parts.delete(contribution);
        stop();
      }
    });
    for (const contribution of contributions.filter(each => !this.#parts.has(each))) {
      const isTable = contribution.widget instanceof qx.ui.table.Table;
      const part = isTable ? this.#followTable(contribution) : this.#followPane(contribution);
      this.#parts.set(contribution, part);
      if (this.#values) {
        part.apply(this.#values[contribution.id]);
      }
    }
  }

  /**
   * @param {Record<string, unknown>} values
   */
  load(values) {
    const isFirst = !this.#values;
    this.#values = values;
    if (isFirst) {
      this.#parts.forEach(({ apply }, { id }) => apply(values[id]));
    }
  }

  /** Call it when the plugin stops. What remains gets its original sizes, because the next user may want others */
  stop() {
    this.show([]);
    this.#values = null;
  }

  /**
   * The value of a pane is the share of its first part, so it fits into a window of any size.
   *
   * @param {Contribution} contribution
   * @returns {{apply: (value: unknown) => void, stop: () => void}}
   */
  #followPane({ id, widget: pane }) {
    const read = () => {
      const [first, second] = pane.getChildren().map(child => child.getLayoutProperties().flex);
      return Math.round((first / (first + second)) * 10000) / 10000;
    };
    const write = share => {
      const [first, second] = pane.getChildren();
      first.setLayoutProperties({ flex: share });
      second.setLayoutProperties({ flex: 1 - share });
    };
    const original = read();
    let present = original;
    // The pane announces no change. It has set the sizes before these listeners are called
    const blocker = pane.getBlocker();
    const listeners = ["pointerup", "losecapture"].map(type =>
      blocker.addListener(type, () => {
        const share = read();
        if (share !== present) {
          present = share;
          this.fireDataEvent("change", { [id]: share });
        }
      })
    );
    return {
      apply: value => {
        if (typeof value === "number" && value > 0 && value < 1) {
          present = value;
          write(value);
        }
      },
      stop: () => {
        if (!pane.isDisposed()) {
          listeners.forEach(listener => blocker.removeListenerById(listener));
          write(original);
        }
      }
    };
  }

  /**
   * @param {Contribution} contribution
   * @returns {{apply: (value: unknown) => void, stop: () => void}}
   */
  #followTable({ id, widget: table, widths: originalWidths }) {
    const { Columns } = bibliograph.plugins.preferences;
    const model = table.getTableColumnModel();
    const ids = originalWidths.map((_, index) => table.getTableModel().getColumnId(index));
    let widths = originalWidths;
    let isApplying = false;
    let isWaiting = false;

    /** @returns {bibliograph.plugins.preferences.Columns.Column[]} in the order of display */
    const read = () =>
      ids
        .map((_, position) => model.getOverallColumnAtX(position))
        .map(index => ({ id: ids[index], visible: model.isColumnVisible(index), width: widths[index] }));
    const setWidths = changed => {
      widths = changed;
      widths.forEach((width, index) => model.getBehavior().setWidth(index, width));
    };
    const write = columns => {
      isApplying = true;
      const order = columns.map(column => ids.indexOf(column.id));
      model.setColumnsOrder(order);
      columns.forEach(({ visible }, position) => model.setColumnVisible(order[position], visible));
      setWidths(ids.map(each => columns.find(column => column.id === each).width));
      isApplying = false;
    };
    // One action of the user can cause several events
    const announce = () => {
      if (!isApplying && !isWaiting) {
        isWaiting = true;
        Promise.resolve().then(() => {
          isWaiting = false;
          this.fireDataEvent("change", { [id]: read() });
        });
      }
    };
    const original = read();
    const listeners = [
      model.addListener("visibilityChanged", () => {
        if (!isApplying) {
          // Otherwise, the last column gets the space of a hidden one, and the table looks different after a reload
          setWidths(widths);
          announce();
        }
      }),
      model.addListener("orderChanged", announce),
      model.addListener("widthChanged", event => {
        // All other changes follow from the size of the table
        if (event.getData().isPointerAction) {
          const visible = model.getVisibleColumns();
          setWidths(Columns.measure(widths, new Map(visible.map(index => [index, model.getColumnWidth(index)]))));
          announce();
        }
      })
    ];
    const menuListener = table.addListener("columnVisibilityMenuCreateEnd", event => {
      // The last entry of the menu, "Reset column widths", would return to the widths that the user has chosen
      const reset = event.getData().menu.getChildren().at(-1);
      reset.addListener("execute", () => {
        setWidths(originalWidths);
        announce();
      });
    });
    return {
      apply: value => {
        if (value) {
          write(Columns.combine(value, original));
        }
      },
      stop: () => {
        if (!table.isDisposed()) {
          listeners.forEach(listener => model.removeListenerById(listener));
          table.removeListenerById(menuListener);
          write(original);
        }
      }
    };
  }
}
