/**
 * Tells who has created an item and who has changed it last. A button shows everybody who has changed it.
 *
 * Object IDs: `text`, `all` for the button, and `list`
 */
@qx.define.Class({ include: [qx.locale.MTranslation] })
class PeopleLine extends qx.ui.container.Composite {
  /**
   * @typedef {{name: string, created: string|null, modified: string|null}} Contributor
   *   times in UTC. An empty text if the time is not known, null if this person has not done it
   */

  constructor() {
    super(new qx.ui.layout.VBox(4));
    this.set({ padding: 10, textColor: "text-muted", visibility: "excluded" });
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    line.add(this.getQxObject("text"), { flex: 1 });
    line.add(this.getQxObject("all"));
    this.add(line);
    this.add(this.getQxObject("list"));
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  text() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true, selectable: true });
  }

  /** @returns {qx.ui.form.ToggleButton} */
  @qx.define.Object()
  all() {
    const button = new qx.ui.form.ToggleButton(this.tr("All editors")).set({ allowGrowY: false });
    button.addListener("changeValue", event => this.getQxObject("list").setVisibility(event.getData() ? "visible" : "excluded"));
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  list() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true, selectable: true, visibility: "excluded" });
  }

  /**
   * @param {Contributor[]} people nobody if it is not known
   */
  showPeople(people) {
    const creator = people.find(({ created }) => created !== null);
    const editors = people.filter(({ modified }) => modified !== null).sort((a, b) => b.modified.localeCompare(a.modified));
    const [last] = editors;
    const parts = [
      creator && PeopleLine.#say(creator.name, creator.created, this.#createdTexts()),
      last && PeopleLine.#say(last.name, last.modified, this.#changedTexts())
    ];
    this.getQxObject("text").setValue(parts.filter(Boolean).join(" · "));
    const list = editors.map(({ name, modified }) => PeopleLine.#say(name, modified, this.#listTexts()));
    this.getQxObject("list").setValue(list.join("<br>"));
    const hasMore = editors.length > 1;
    this.getQxObject("all").setVisibility(hasMore ? "visible" : "excluded");
    if (!hasMore) {
      this.getQxObject("all").setValue(false);
    }
    this.setVisibility(people.length ? "visible" : "excluded");
  }

  /** @returns {Texts} */
  #createdTexts() {
    return {
      dated: (name, time) => this.tr("Created by %1 on %2", name, time),
      undated: name => this.tr("Created by %1", name),
      unknown: this.tr("a former user")
    };
  }

  /** @returns {Texts} */
  #changedTexts() {
    return {
      dated: (name, time) => this.tr("Last changed by %1 on %2", name, time),
      undated: name => this.tr("Last changed by %1", name),
      unknown: this.tr("a former user")
    };
  }

  /** @returns {Texts} */
  #listTexts() {
    return {
      dated: (name, time) => this.tr("%1 on %2", name, time),
      undated: name => name,
      unknown: this.tr("A former user")
    };
  }

  /**
   * @typedef {{dated: (name: string, time: string) => string, undated: (name: string) => string, unknown: string}} Texts
   * @param {string} name
   * @param {string} time
   * @param {Texts} texts
   * @returns {string} HTML
   */
  static #say(name, time, texts) {
    const shown = qx.bom.String.escape(name || String(texts.unknown));
    if (!time) {
      return String(texts.undated(shown));
    }
    const language = qx.locale.Manager.getInstance().getLanguage();
    const local = new Date(time).toLocaleString(language, { dateStyle: "medium", timeStyle: "short" });
    return String(texts.dated(shown, local));
  }
}
