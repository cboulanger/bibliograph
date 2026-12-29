/* global qxl */
/**
 * Asks how to update the copies of many items: which kinds of differences, and in which libraries. The widgets are in
 * `ManyWindow.xml`. The values are `{clear, complete}`, and {@link #getLibraries} returns the libraries.
 *
 * Object IDs: `clear`, `complete`, `clearCount`, `completeCount`, `openCount`, `library-<number>` for the ticks of the libraries,
 * `library-<number>-count`, `cancel` and `update`.
 *
 * @typedef {{clear: string[], complete: string[], is_open: boolean}} ItemDifferences `clear` and `complete` have the libraries that change
 * @typedef {{id: string, name: string, can_edit: boolean}} ConcernedLibrary
 * @typedef {{items: ItemDifferences[], libraries: ConcernedLibrary[]}} Differences
 */
@qx.define.Class()
class ManyWindow extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.locations.markup.ManyWindow;

  /** @type {ItemDifferences[]} */
  #items = [];

  /** @type {Set<string>} IDs of the libraries that shall change */
  #chosen;

  /** @type {Array<{id: string, canEdit: boolean, label: qx.ui.basic.Label}>} */
  #libraries = [];

  /**
   * @param {Differences} differences
   * @param {(library: string, name: string) => string} nameOf the name of a library that tells it from all others
   */
  constructor({ items, libraries }, nameOf) {
    super();
    this.#items = items;
    this.#chosen = new Set(libraries.filter(library => library.can_edit).map(({ id }) => id));
    this.getWidget().setCaption(this.trn("Update copies of 1 item", "Update copies of %1 items", items.length, items.length));
    const message = this.getQxObject("message");
    const count = test => items.filter(test).length;
    const show = (id, number) => this.getQxObject(id).setValue(this.trn("1 item", "%1 items", number, number));
    show("clearCount", count(({ clear }) => clear.length));
    show("completeCount", count(({ complete }) => complete.length));
    show("openCount", count(item => item.is_open));
    this.getQxObject("open").setVisibility(items.some(item => item.is_open) ? "visible" : "excluded");
    message.setValue(
      items.length ? this.tr("Some items can have differences of several kinds.") : this.tr("The copies of these items do not differ.")
    );
    if (!items.length) {
      ["kinds", "targets", "hint"].forEach(id => this.getQxObject(id).exclude());
    }
    libraries.forEach((library, index) => this.#addLibrary(library, nameOf(library.id, library.name), index));
    ["clear", "complete"].forEach(id => this.getQxObject(id).addListener("changeValue", () => this.#showCounts()));
    this.#showCounts();
  }

  /** @returns {string[]} IDs of the libraries that shall change */
  getLibraries() {
    return [...this.#chosen];
  }

  /** Shows what would change */
  #showCounts() {
    const wanted = this.#items.map(item => this.#changedIn(item));
    this.#libraries.forEach(({ id, canEdit, label }) => {
      const number = wanted.filter(changed => changed.has(id)).length;
      label.setValue(canEdit ? this.trn("1 item changes", "%1 items change", number, number) : this.tr("You cannot change it"));
    });
    const number = wanted.filter(changed => [...changed].some(id => this.#chosen.has(id))).length;
    this.getQxObject("update").set({ label: this.trn("Update 1 item", "Update %1 items", number, number), enabled: number > 0 });
  }

  /**
   * @param {ItemDifferences} item
   * @returns {Set<string>} the libraries in which copies of the item are outdated, as far as the user wants to update them
   */
  #changedIn({ clear, complete }) {
    const isWanted = id => this.getQxObject(id).getValue();
    return new Set([...(isWanted("clear") ? clear : []), ...(isWanted("complete") ? complete : [])]);
  }

  /**
   * @param {ConcernedLibrary} library
   * @param {string} name
   * @param {number} index
   */
  #addLibrary({ id, can_edit: canEdit }, name, index) {
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(8));
    const box = new qx.ui.form.CheckBox(name).set({ value: canEdit, enabled: canEdit });
    box.addListener("changeValue", event => {
      if (event.getData()) {
        this.#chosen.add(id);
      } else {
        this.#chosen.delete(id);
      }
      this.#showCounts();
    });
    const label = new qx.ui.basic.Label().set({ textColor: "text-muted", alignY: "middle" });
    line.add(box);
    line.add(new qx.ui.core.Spacer(), { flex: 1 });
    line.add(label);
    this.getQxObject("libraries").add(line);
    this.addOwnedQxObject(box, `library-${index}`);
    this.addOwnedQxObject(label, `library-${index}-count`);
    this.#libraries.push({ id, canEdit, label });
  }
}
