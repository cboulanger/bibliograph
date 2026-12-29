/**
 * A heading with lines below it: a library, or entries that do not count as duplicates, which can be folded. The page adds the
 * lines, because they belong to its hierarchy.
 *
 * Object IDs: `name` and `note` of a library, `heading` and `link` of what is folded.
 */
@qx.define.Class({ events: { toggle: "qx.event.type.Data" } })
class DuplicateGroup extends qx.ui.container.Composite {
  #line = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" })).set({ padding: [2, 10] });
  #lines = new qx.ui.container.Composite(new qx.ui.layout.VBox());

  constructor() {
    super(new qx.ui.layout.VBox());
    this.set({ padding: [6, 0], decorator: "border-bottom" });
    super.add(this.#line);
    super.add(this.#lines);
  }

  /**
   * Shows the name of a library.
   *
   * @param {string} name plain text
   * @param {string} note
   * @param {boolean} isLocked whether the user cannot change the library
   */
  showLibrary(name, note, isLocked) {
    this.#line.add(new qx.ui.basic.Image("@BootstrapIcons/collection/14").set({ alignY: "middle" }));
    this.getQxObject("name").setValue(name);
    this.#line.add(this.getQxObject("name"));
    this.#line.add(new qx.ui.core.Spacer(), { flex: 1 });
    if (isLocked) {
      this.#line.add(new qx.ui.basic.Image("@BootstrapIcons/lock/12").set({ alignY: "middle", textColor: "text-muted" }));
    }
    this.getQxObject("note").setValue(note);
    this.#line.add(this.getQxObject("note"));
  }

  /**
   * Shows a heading that folds the lines.
   *
   * @param {string} label
   * @param {boolean} isOpen
   * @param {{label: string, show: () => unknown}|null} link another place that shows more
   */
  showFolded(label, isOpen, link) {
    const heading = this.getQxObject("heading");
    heading.set({ label, icon: `@BootstrapIcons/chevron-${isOpen ? "down" : "right"}/12` });
    heading.getContentElement().setAttribute("aria-expanded", String(isOpen));
    heading.addListener("execute", () => this.fireDataEvent("toggle", !isOpen));
    this.#line.add(heading);
    this.#line.add(new qx.ui.core.Spacer(), { flex: 1 });
    if (link) {
      this.getQxObject("link").setValue(link.label);
      this.getQxObject("link").addListener("tap", link.show);
      this.#line.add(this.getQxObject("link"));
    }
  }

  /**
   * @param {bibliograph.plugins.duplicates.DuplicateLine} line
   */
  addLine(line) {
    this.#lines.add(line);
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  name() {
    return new qx.ui.basic.Label().set({ font: "bold", alignY: "middle" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  heading() {
    return new qx.ui.form.Button().set({ appearance: "flat-button", padding: [2, 4, 2, 0], alignY: "middle" });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  note() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", alignY: "middle" });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  link() {
    return new qx.ui.basic.Label().set({ textColor: "link", cursor: "pointer", alignY: "middle" });
  }
}
