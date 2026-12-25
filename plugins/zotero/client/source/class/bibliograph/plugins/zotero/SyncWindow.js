/* global qxl */
/**
 * Shows how a library is synchronized with Zotero, and lets users decide which version of an item to keep. The widgets are in
 * `SyncWindow.xml`: `status`, `problems`, `synchronize` and `close`, and for conflicts `conflicts` (a list), `differences`,
 * `local` and `remote`.
 *
 * @typedef {{key: string, type: string, title: string, is_deleted: boolean,
 *   differences: Array<{name: string, mine: string, theirs: string}>}} Conflict
 */
@qx.decorator.Class({ name: "bibliograph.plugins.zotero.SyncWindow" })
class SyncWindow extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.zotero.markup.SyncWindow;

  /** Longer texts, for example abstracts, are cut */
  static LENGTH = 200;

  #options;

  /**
   * @param {object} options all functions show errors themselves
   * @param {() => Promise<void>} options.synchronize
   * @param {(key: string, keep: "local"|"remote") => Promise<void>} options.decide
   * @param {(name: string) => string} options.getLabel name of a field for users
   */
  constructor(options) {
    super();
    this.#options = options;
    this.getQxObject("conflicts").addListener("changeSelection", () => this.#showSelected());
  }

  /**
   * @param {string} text
   * @param {string[]} problems
   * @param {boolean} isRunning whether the library is being synchronized
   */
  showStatus(text, problems, isRunning) {
    this.getQxObject("status").setValue(qx.bom.String.escape(text));
    const label = this.getQxObject("problems");
    label.setValue(problems.map(problem => qx.bom.String.escape(problem)).join("<br>"));
    label.setVisibility(problems.length ? "visible" : "excluded");
    this.getQxObject("synchronize").setEnabled(!isRunning);
  }

  /**
   * @param {Conflict[]} conflicts
   */
  showConflicts(conflicts) {
    const list = this.getQxObject("conflicts");
    const selected = list.getSelection()[0]?.getModel().key;
    list.removeAll().forEach(item => item.destroy());
    conflicts.forEach(conflict => list.add(new qx.ui.form.ListItem(conflict.title || "–", null, conflict)));
    const items = list.getChildren();
    if (items.length) {
      list.setSelection([items.find(item => item.getModel().key === selected) ?? items[0]]);
    }
    this.getQxObject("decisions").setVisibility(items.length ? "visible" : "excluded");
    this.#showSelected();
  }

  /** Keeps the version in Bibliograph */
  keepLocal() {
    this.#decide("local");
  }

  /** Keeps the version in Zotero */
  keepRemote() {
    this.#decide("remote");
  }

  /** Synchronizes the library now */
  synchronize() {
    this.#options.synchronize();
  }

  /**
   * @param {"local"|"remote"} keep
   */
  async #decide(keep) {
    const conflict = this.#selected();
    if (conflict) {
      const buttons = ["local", "remote"].map(id => this.getQxObject(id));
      buttons.forEach(button => button.setEnabled(false));
      await this.#options.decide(conflict.key, keep);
      buttons.forEach(button => button.isDisposed() || button.setEnabled(true));
    }
  }

  /** @returns {Conflict|undefined} */
  #selected() {
    return this.getQxObject("conflicts").getSelection()[0]?.getModel();
  }

  /** Shows what is different in the selected item */
  #showSelected() {
    const conflict = this.#selected();
    if (!conflict) {
      return;
    }
    const show = text => {
      const cut = text.length > SyncWindow.LENGTH ? `${text.slice(0, SyncWindow.LENGTH)} …` : text;
      return qx.bom.String.escape(cut || "–");
    };
    const lines = conflict.is_deleted ?
      [this.tr("The item was deleted in Zotero.")] :
      conflict.differences.flatMap(({ name, mine, theirs }) => [
        `<b>${qx.bom.String.escape(this.#options.getLabel(name))}</b>`,
        this.tr("In Bibliograph: %1", show(mine)),
        this.tr("In Zotero: %1", show(theirs))
      ]);
    this.getQxObject("differences").setValue(lines.join("<br>"));
  }
}
