/** Unit tests of {@link bibliograph.ui.MenuSlot} */
@qx.decorator.Class()
class MenuSlot extends qx.dev.unit.TestCase {
  /** @type {qx.ui.toolbar.MenuButton} */
  #owner;

  /** @type {number[]} how many visible entries the slot has reported */
  #reports;

  /** Whether entries tell which plugin they come from */
  #isAdmin = false;

  setUp() {
    this.#owner = new qx.ui.toolbar.MenuButton("Menu", null, new qx.ui.menu.Menu());
    this.#reports = [];
  }

  tearDown() {
    this.#owner.getMenu().dispose();
    this.#owner.dispose();
  }

  "test shows entries in the order of the sections, with headings and lines where they are needed"() {
    const slot = this.#createSlot([{ id: "a", label: "A" }, { id: "b", label: "B" }, { id: "c" }]);
    const [first, second, third] = [this.#entry("x", "c"), this.#entry("y", "b"), this.#entry("y-2", "b")];
    this.assertEquals("", this.#visible());
    slot.show([first, second, third]);
    this.assertEquals("B,y,y-2,-,x", this.#visible());
    this.assertIdentical(third.widget, this.#owner.getQxObject("y-2"));

    slot.show([third]);
    this.assertEquals("B,y-2", this.#visible());
    this.assertFalse(this.#owner.hasOwnedQxObject("x"));
    slot.show([]);
    this.assertEquals("", this.#visible());
  }

  "test follows the visibility of the entries"() {
    const slot = this.#createSlot([{ id: "a", label: "A" }, { id: "b", label: "B" }]);
    const [first, second] = [this.#entry("x", "a"), this.#entry("y", "b")];
    first.widget.exclude();
    slot.show([first, second]);
    this.assertEquals("B,y", this.#visible());
    first.widget.show();
    this.assertEquals("A,x,-,B,y", this.#visible());
    this.assertEquals(2, this.#reports.at(-1));
    first.widget.exclude();
    second.widget.exclude();
    this.assertEquals("", this.#visible());
    this.assertEquals(0, this.#reports.at(-1));
  }

  "test refuses wrong sections and IDs, and stays as it is"() {
    const slot = this.#createSlot([{ id: "a" }]);
    const entry = this.#entry("x", "a");
    slot.show([entry]);
    this.assertException(() => slot.show([this.#entry("y", "other")]), Error, /unknown section "other"/);
    this.assertException(() => slot.show([this.#entry("y")]), Error, /unknown section/);
    this.assertException(() => slot.show([{ ...this.#entry("y", "a"), plugin: "z" }]), Error, /has to be "z"/);
    this.assertEquals("x", this.#visible());
  }

  "test works without sections"() {
    this.#createSlot().show([this.#entry("x"), this.#entry("y")]);
    this.assertEquals("x,y", this.#visible());
  }

  "test shows own entries with the contributions, in their order"() {
    const slot = this.#createSlot();
    slot.show([{ ...this.#entry("x"), order: 5 }]);
    const own = this.#entry("o");
    slot.setOwn([own, { ...this.#entry("o-2"), order: 10 }]);
    this.assertEquals("o,x,o-2", this.#visible());
    slot.setOwn([own]);
    this.assertEquals("o,x", this.#visible());
    slot.show([]);
    this.assertEquals("o", this.#visible());
  }

  "test changes a heading"() {
    const slot = this.#createSlot([{ id: undefined, label: " " }]);
    slot.show([this.#entry("x")]);
    slot.setHeading(undefined, "Books");
    this.assertEquals("Books,x", this.#visible());
  }

  "test tells only administrators which plugin an entry comes from"() {
    const slot = this.#createSlot();
    const entries = [this.#entry("x"), { ...this.#entry("y"), source: "z/extension.js" }];
    slot.show(entries);
    const menu = this.#owner.getMenu();
    const open = isAdmin => {
      this.#isAdmin = isAdmin;
      menu.exclude();
      menu.show();
      return entries.map(({ widget }) => widget.getChildControl("shortcut").getValue()).join();
    };
    this.assertEquals(",", open(false));
    this.assertEquals("x,z", open(true));
    this.assertEquals(",", open(false));
    menu.exclude();
  }

  /**
   * @param {Array<{id: string, label?: string}>} [sections]
   * @returns {bibliograph.ui.MenuSlot}
   */
  #createSlot(sections) {
    return new bibliograph.ui.MenuSlot(this.#owner, this.#owner.getMenu(), {
      sections,
      onChange: ({ length }) => this.#reports.push(length),
      showsSources: () => this.#isAdmin
    });
  }

  /**
   * @param {string} id
   * @param {string} [section]
   * @returns {{id: string, plugin: string, section: string|undefined, widget: qx.ui.menu.Button}}
   */
  #entry(id, section) {
    return { id, plugin: id[0], section, widget: new qx.ui.menu.Button(id) };
  }

  /** @returns {string} what is visible in the menu, with a hyphen for lines */
  #visible() {
    const text = child => (child instanceof qx.ui.menu.Separator ? "-" : child.getLabel?.() ?? child.getValue());
    const children = this.#owner.getMenu().getChildren();
    return children.filter(child => child.getVisibility() === "visible").map(text).join();
  }
}
