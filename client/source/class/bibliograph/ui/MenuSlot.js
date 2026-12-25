/**
 * Shows the contributions to a menu of the toolbar in sections, and gives them object IDs. The headings of the sections and
 * the lines between them are visible only if there is a visible entry below them, so plugins can hide their entries.
 *
 * @typedef {{id: string, widget: qx.ui.menu.AbstractButton, plugin: string, order: number, section?: string}} Entry
 */
@qx.decorator.Class({ name: "bibliograph.ui.MenuSlot" })
class MenuSlot {
  /** @type {Entry[]} */
  #shown = [];

  /** @type {Map<string|undefined, {separator: qx.ui.menu.Separator, heading: qx.ui.basic.Label|null}>} */
  #sections;

  #owner;
  #menu;
  #onChange;

  /**
   * @param {qx.ui.core.Widget} owner object that owns the entries, and so becomes part of their IDs
   * @param {qx.ui.menu.Menu} menu
   * @param {object} [options]
   * @param {Array<{id: string, label?: string}>} [options.sections] in the order of display. Without them, contributions
   *   have no `section`
   * @param {(isFilled: boolean) => void} [options.onChange] is called with every update, and told whether there are visible
   *   entries
   */
  constructor(owner, menu, { sections = [{ id: undefined }], onChange = () => {} } = {}) {
    this.#owner = owner;
    this.#menu = menu;
    this.#onChange = onChange;
    this.#sections = new Map(sections.map(({ id, label }) => [id, this.#createSection(label)]));
    this.#update();
  }

  /**
   * Adds new entries and destroys those that are gone.
   *
   * @param {Entry[]} contributions sorted by their order
   * @throws {Error} if a contribution is not valid. Then nothing changes
   */
  show(contributions) {
    contributions.forEach(contribution => this.#check(contribution));
    for (const { widget } of this.#shown.filter(entry => !contributions.includes(entry))) {
      this.#menu.remove(widget);
      this.#owner.removeOwnedQxObject(widget);
      widget.destroy();
    }
    for (const { id, widget } of contributions.filter(entry => !this.#shown.includes(entry))) {
      this.#owner.addOwnedQxObject(widget, id);
      widget.addListener("changeVisibility", () => this.#update());
    }
    this.#shown = [...contributions];
    this.#menu.removeAll();
    for (const [id, { separator, heading }] of this.#sections) {
      const entries = this.#shown.filter(({ section }) => section === id).map(({ widget }) => widget);
      [separator, heading, ...entries].filter(Boolean).forEach(widget => this.#menu.add(widget));
    }
    this.#update();
  }

  /** Shows the headings and lines that fit the visible entries */
  #update() {
    let isFilled = false;
    for (const [id, { separator, heading }] of this.#sections) {
      const isVisible = this.#shown.some(({ section, widget }) => section === id && widget.getVisibility() === "visible");
      separator.setVisibility(isVisible && isFilled ? "visible" : "excluded");
      heading?.setVisibility(isVisible ? "visible" : "excluded");
      isFilled ||= isVisible;
    }
    this.#onChange(isFilled);
  }

  /**
   * @param {string} [label]
   * @returns {{separator: qx.ui.menu.Separator, heading: qx.ui.basic.Label|null}}
   */
  #createSection(label) {
    // The layout of menus measures the columns of all widgets that are not anonymous
    const heading = label ? new qx.ui.basic.Label(label).set({ appearance: "menu-heading", anonymous: true }) : null;
    return { separator: new qx.ui.menu.Separator(), heading };
  }

  /**
   * @param {Entry} contribution
   */
  #check(contribution) {
    bibliograph.ui.Slot.check(contribution);
    const { id, section } = contribution;
    if (!this.#sections.has(section)) {
      const known = [...this.#sections.keys()].filter(Boolean).join(", ");
      throw new Error(`The contribution "${id}" has the unknown section "${section}". Sections of this menu: ${known || "none"}`);
    }
  }
}
