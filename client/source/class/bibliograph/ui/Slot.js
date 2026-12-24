/**
 * Shows the contributions to an extension point in a container, and gives them object IDs.
 */
@qx.decorator.Class({ name: "bibliograph.ui.Slot" })
class Slot {
  /** @type {Array<{id: string, widget: qx.ui.core.Widget, plugin: string}>} */
  #shown = [];

  #owner;
  #container;

  /**
   * @param {qx.ui.core.Widget} owner object that owns the widgets, and so becomes part of their IDs
   * @param {qx.ui.core.Widget} [container] widget they are added to, by default the owner
   */
  constructor(owner, container = owner) {
    this.#owner = owner;
    this.#container = container;
  }

  /**
   * Adds new widgets and destroys those that are gone.
   *
   * @param {Array<{id: string, widget: qx.ui.core.Widget, plugin: string}>} contributions in the order of display
   */
  show(contributions) {
    const gone = this.#shown.filter(shown => !contributions.includes(shown));
    this.#shown = this.#shown.filter(shown => contributions.includes(shown));
    for (const { widget } of gone) {
      this.#container.remove(widget);
      this.#owner.removeOwnedQxObject(widget);
      widget.destroy();
    }
    contributions.forEach((contribution, index) => {
      if (!this.#shown.includes(contribution)) {
        Slot.#check(contribution);
        this.#owner.addOwnedQxObject(contribution.widget, contribution.id);
        this.#container.addAt(contribution.widget, index);
        this.#shown.splice(index, 0, contribution);
      }
    });
  }

  /**
   * @param {{id: string, widget: qx.ui.core.Widget, plugin: string}} contribution
   */
  static #check({ id, widget, plugin }) {
    const owner = bibliograph.runtime.Context.owner(plugin);
    if (id !== owner && !String(id).startsWith(`${owner}-`)) {
      throw new Error(`The ID "${id}" has to be "${owner}" or start with "${owner}-"`);
    }
    if (!(widget instanceof qx.ui.core.Widget)) {
      throw new TypeError(`The contribution "${id}" needs a widget`);
    }
  }
}
