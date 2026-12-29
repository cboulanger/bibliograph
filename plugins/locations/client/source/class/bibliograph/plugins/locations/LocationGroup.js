/**
 * An item in one library: the name of the library, how the item is connected with the one in the editor, and a line for each
 * folder. The page adds the lines, because they belong to its hierarchy.
 *
 * Object IDs: `name`, `state`, `about`, `relation`, `message`.
 */
@qx.define.Class({ events: { open: "qx.event.type.Event" } })
class LocationGroup extends qx.ui.container.Composite {
  /**
   * @param {object} options plain texts
   * @param {string} options.name
   * @param {boolean} [options.isLibrary] whether the name is that of a library, which can be opened
   * @param {string} [options.about] what tells the item from the one in the editor
   * @param {{text: string, isCurrent: boolean}|null} [options.state] how the values compare with those of the other copies
   * @param {string} [options.relation]
   * @param {string} [options.acronym] of the vocabulary of the relation
   * @param {string} [options.message] what there is instead of lines
   */
  constructor({ name, isLibrary = true, about = "", state = null, relation = "", acronym = "", message = "" }) {
    super(new qx.ui.layout.VBox());
    this.set({ padding: [6, 0, 8, 0], decorator: "border-bottom" });
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" })).set({ padding: [2, 10] });
    const heading = this.getQxObject("name");
    heading.setValue(name);
    if (isLibrary) {
      line.add(new qx.ui.basic.Image("@BootstrapIcons/collection/14").set({ alignY: "middle" }));
      heading.set({ cursor: "pointer", focusable: true });
      heading.addListener("tap", () => this.fireEvent("open"));
      heading.addListener("keypress", event => {
        if (event.getKeyIdentifier() === "Enter") {
          this.fireEvent("open");
        }
      });
    }
    line.add(heading);
    if (state) {
      this.getQxObject("state").set({
        label: state.text,
        toolTipText: state.text,
        icon: `@BootstrapIcons/${state.isCurrent ? "check-lg" : "arrow-repeat"}/14`,
        textColor: state.isCurrent ? "text-muted" : null
      });
      line.add(this.getQxObject("state"));
    }
    this.getQxObject("about").set({ value: about, toolTipText: about || null });
    line.add(this.getQxObject("about"), { flex: 1 });
    this.getQxObject("relation").setValue(relation);
    line.add(this.getQxObject("relation"));
    if (acronym) {
      line.add(new qx.ui.form.Tag(acronym).set({ textColor: "text-muted", alignY: "middle", allowGrowY: false }));
    }
    this.add(line);
    if (message) {
      this.getQxObject("message").setValue(message);
      this.add(this.getQxObject("message"));
    }
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  name() {
    return new qx.ui.basic.Label().set({ font: "bold", alignY: "middle" });
  }

  /** @returns {qx.ui.basic.Atom} */
  @qx.define.Object()
  state() {
    return new qx.ui.basic.Atom().set({ alignY: "middle", allowShrinkX: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  about() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", alignY: "middle", allowGrowX: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  relation() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", alignY: "middle" });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  message() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", padding: [4, 10, 4, 28] });
  }
}
