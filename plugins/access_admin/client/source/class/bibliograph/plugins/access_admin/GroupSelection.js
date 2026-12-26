/**
 * The selection of a {@link bibliograph.plugins.access_admin.GroupedList}. Headers cannot be selected, and an entry stays
 * selected when its group is closed.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.access_admin.GroupSelection" })
class GroupSelection extends qx.ui.core.selection.ScrollArea {
  /**
   * @param {qx.ui.core.Widget} item
   * @returns {boolean} the user, for example with the arrow keys, reaches only entries of open groups
   */
  _isItemSelectable(item) {
    return item instanceof qx.ui.form.ListItem && (!this._userInteraction || super._isItemSelectable(item));
  }

  /** @param {qx.ui.core.Widget} item */
  _scrollItemIntoView(item) {
    if (item.isVisible()) {
      super._scrollItemIntoView(item);
    }
  }
}
