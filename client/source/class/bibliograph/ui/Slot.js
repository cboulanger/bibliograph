/**
 * Shows the contributions to an extension point in a container, and gives them object IDs.
 */
@qx.define.Class()
class Slot {
  /** @type {Array<{id: string, widget: qx.ui.core.Widget, plugin: string}>} */
  #shown = [];

  #owner;
  #container;
  #frame;

  /**
   * @param {qx.ui.core.Widget} owner object that owns the widgets, and so becomes part of their IDs
   * @param {object} [options]
   * @param {qx.ui.core.Widget} [options.container] widget they are added to, by default the owner
   * @param {qx.ui.core.Widget} [options.frame] widget that is visible only while there are contributions, for example the
   *   button of a menu
   */
  constructor(owner, { container = owner, frame = null } = {}) {
    this.#owner = owner;
    this.#container = container;
    this.#frame = frame;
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
      if (this.#container.getChildren().includes(widget)) {
        this.#container.remove(widget); // The plugin can have moved it to a browser window
      }
      this.#owner.removeOwnedQxObject(widget);
      widget.destroy();
    }
    contributions.forEach((contribution, index) => {
      if (!this.#shown.includes(contribution)) {
        Slot.check(contribution);
        this.#owner.addOwnedQxObject(contribution.widget, contribution.id);
        this.#container.addAt(contribution.widget, index);
        this.#shown.splice(index, 0, contribution);
      }
    });
    this.#frame?.setVisibility(contributions.length ? "visible" : "excluded");
  }

  /**
   * @param {{id: string, widget: qx.ui.core.Widget, plugin: string}} contribution
   * @throws {Error} if the ID does not belong to the plugin, or if there is no widget. The core may use all IDs
   */
  static check({ id, widget, plugin }) {
    const owner = bibliograph.runtime.Context.owner(plugin);
    if (owner !== "core" && id !== owner && !String(id).startsWith(`${owner}-`)) {
      throw new Error(`The ID "${id}" has to be "${owner}" or start with "${owner}-"`);
    }
    if (!(widget instanceof qx.ui.core.Widget)) {
      throw new TypeError(`The contribution "${id}" needs a widget`);
    }
  }
}
