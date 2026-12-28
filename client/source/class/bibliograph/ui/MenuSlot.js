/**
 * Shows the contributions to a menu, or to the toolbar itself, in sections, and gives them object IDs. The headings of the
 * sections and the lines between them are visible only if there is a visible entry below them, so plugins can hide their
 * entries.
 *
 * @typedef {{id: string, widget: qx.ui.core.Widget, plugin: string, order?: number, section?: string, source?: string}} Entry
 *   `source` is the plugin that an entry comes from, if another one has made the widget
 */
@qx.decorator.Class()
class MenuSlot {
  /** @type {Entry[]} */
  #contributed = [];

  /** @type {Entry[]} entries of the owner of the menu, which can change at any time */
  #own = [];

  /** @type {Entry[]} */
  #shown = [];

  /** @type {Map<string|undefined, {separator: qx.ui.core.Widget, heading: qx.ui.basic.Label|null}>} */
  #sections;

  #owner;
  #menu;
  #onChange;
  #createSeparator;

  /**
   * @param {qx.ui.core.Widget} owner object that owns the entries, and so becomes part of their IDs
   * @param {qx.ui.menu.Menu|qx.ui.toolbar.Part} menu
   * @param {object} [options]
   * @param {Array<{id: string, label?: string}>} [options.sections] in the order of display. Without them, contributions
   *   have no `section`
   * @param {(entries: qx.ui.core.Widget[]) => void} [options.onChange] is called with every update, and receives the visible
   *   entries
   * @param {() => qx.ui.core.Widget} [options.createSeparator]
   * @param {() => boolean} [options.showsSources] is asked whenever the menu opens: whether each entry tells which plugin it
   *   comes from
   */
  constructor(owner, menu, options = {}) {
    const { sections = [{ id: undefined }], onChange = () => {}, createSeparator = () => new qx.ui.menu.Separator(), showsSources } = options;
    this.#owner = owner;
    this.#menu = menu;
    this.#onChange = onChange;
    this.#createSeparator = createSeparator;
    this.#sections = new Map(sections.map(({ id, label }) => [id, this.#createSection(label)]));
    if (showsSources) {
      menu.addListener("changeVisibility", () => menu.isVisible() && this.#showSources(showsSources()));
    }
    this.#update();
  }

  /**
   * Adds new entries and destroys those that are gone.
   *
   * @param {Entry[]} contributions
   * @throws {Error} if a contribution is not valid. Then nothing changes
   */
  show(contributions) {
    contributions.forEach(contribution => this.#check(contribution));
    this.#contributed = [...contributions];
    this.#render();
  }

  /**
   * The same for entries of the owner of the menu, which are shown together with the contributions
   *
   * @param {Entry[]} entries
   * @throws {Error} if an entry is not valid. Then nothing changes
   */
  setOwn(entries) {
    entries.forEach(entry => this.#check(entry));
    this.#own = [...entries];
    this.#render();
  }

  /**
   * @param {string|undefined} section
   * @param {string} text
   */
  setHeading(section, text) {
    this.#sections.get(section).heading.setValue(text);
  }

  /** Shows all entries, sorted by their order */
  #render() {
    const entries = [...this.#own, ...this.#contributed].sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
    for (const { widget } of this.#shown.filter(entry => !entries.includes(entry))) {
      this.#menu.remove(widget);
      this.#owner.removeOwnedQxObject(widget);
      widget.destroy();
    }
    for (const { id, widget } of entries.filter(entry => !this.#shown.includes(entry))) {
      this.#owner.addOwnedQxObject(widget, id);
      widget.addListener("changeVisibility", () => this.#update());
    }
    this.#shown = entries;
    this.#menu.removeAll();
    for (const [id, { separator, heading }] of this.#sections) {
      const widgets = entries.filter(({ section }) => section === id).map(({ widget }) => widget);
      [separator, heading, ...widgets].filter(Boolean).forEach(widget => this.#menu.add(widget));
    }
    this.#update();
  }

  /**
   * Uses the place for keyboard shortcuts, unless an entry has one
   *
   * @param {boolean} areVisible
   */
  #showSources(areVisible) {
    for (const { widget, plugin, source = plugin } of this.#shown) {
      const shortcut = widget.getCommand()?.toString();
      if (!shortcut) {
        widget.getChildControl("shortcut").setValue(areVisible ? bibliograph.runtime.Context.owner(source) : "");
      }
    }
  }

  /** Shows the headings and lines that fit the visible entries */
  #update() {
    const visible = [];
    for (const [id, { separator, heading }] of this.#sections) {
      const entries = this.#shown.filter(({ section, widget }) => section === id && widget.getVisibility() === "visible");
      separator.setVisibility(entries.length && visible.length ? "visible" : "excluded");
      heading?.setVisibility(entries.length ? "visible" : "excluded");
      visible.push(...entries.map(({ widget }) => widget));
    }
    this.#onChange(visible);
  }

  /**
   * @param {string} [label]
   * @returns {{separator: qx.ui.core.Widget, heading: qx.ui.basic.Label|null}}
   */
  #createSection(label) {
    // The layout of menus measures the columns of all widgets that are not anonymous
    const heading = label ? new qx.ui.basic.Label(label).set({ appearance: "menu-heading", anonymous: true }) : null;
    return { separator: this.#createSeparator(), heading };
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
