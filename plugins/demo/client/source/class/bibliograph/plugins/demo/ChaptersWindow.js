/**
 * The window with all chapters and what the user has done of them.
 *
 * Object IDs: `summary`, `progress`, `chapters` with `<ID of the chapter>` and in it `description` and `start`, `forget`,
 * `reset` and `close`.
 */
@qx.define.Class({
  events: {
    /** The user wants to start a chapter. The data is its ID */
    start: "qx.event.type.Data",

    /** The user wants to begin again with all chapters */
    forget: "qx.event.type.Event",

    /** The user wants the example library as it was at first */
    reset: "qx.event.type.Event"
  }
})
class ChaptersWindow extends bibliograph.Window {
  constructor() {
    super(qx.locale.Manager.tr("Guided tour"));
    this.set({
      layout: new qx.ui.layout.VBox(10),
      width: 560,
      height: 600,
      showMinimize: false,
      contentPadding: 14
    });
    this.add(this.getQxObject("summary"));
    this.add(this.getQxObject("progress"));
    this.add(new qx.ui.container.Scroll(this.getQxObject("chapters")), { flex: 1 });
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(6).set({ alignY: "middle" }));
    buttons.add(this.getQxObject("forget"));
    buttons.add(this.getQxObject("reset"));
    buttons.add(new qx.ui.core.Spacer(), { flex: 1 });
    buttons.add(this.getQxObject("close"));
    this.add(buttons);
    this.addListener("appear", () => this.isDetached() || this.center());
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  summary() {
    return new qx.ui.basic.Label();
  }

  /** @returns {qx.ui.indicator.ProgressBar} */
  @qx.define.Object()
  progress() {
    return new qx.ui.indicator.ProgressBar().set({ height: 6, allowGrowX: true });
  }

  /** @returns {qx.ui.container.Composite} */
  @qx.define.Object()
  chapters() {
    return new qx.ui.container.Composite(new qx.ui.layout.VBox());
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  forget() {
    return this.#createLink(this.tr("Forget my progress"), "forget");
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  reset() {
    return this.#createLink(this.tr("Reset the example library"), "reset");
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object("close")
  closeButton() {
    const button = new qx.ui.form.Button(this.tr("Close"));
    button.addListener("execute", () => this.close());
    return button;
  }

  /**
   * @param {Array<{id: string, title: string, description: string, state: "completed"|"new"|"stopped"|"open",
   *   isNext: boolean}>} chapters `description` is what the second line says
   */
  showChapters(chapters) {
    const completed = chapters.filter(({ state }) => state === "completed").length;
    this.getQxObject("summary").setValue(this.tr("%1 of %2 chapters completed", completed, chapters.length));
    this.getQxObject("progress").set({ maximum: Math.max(chapters.length, 1), value: completed });
    this.getQxObject("forget").setEnabled(chapters.some(({ state }) => state !== "open"));
    const list = this.getQxObject("chapters");
    list.removeAll().forEach(row => {
      list.removeOwnedQxObject(row);
      row.destroy();
    });
    chapters.forEach((chapter, index) => {
      const row = this.#createRow(chapter, index + 1);
      list.add(row);
      list.addOwnedQxObject(row, chapter.id);
    });
  }

  /**
   * @param {{id: string, title: string, description: string, state: string, isNext: boolean}} chapter
   * @param {number} number
   * @returns {qx.ui.container.Composite}
   */
  #createRow({ id, title, description, state, isNext }, number) {
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(12).set({ alignY: "middle" })).set({
      decorator: "border-bottom",
      padding: [9, 4]
    });
    const isCompleted = state === "completed";
    const mark = isCompleted ?
      new qx.ui.basic.Image("@BootstrapIcons/check-circle-fill/22").set({ textColor: "primary" }) :
      new qx.ui.basic.Label(String(number)).set({ textAlign: "center", textColor: isNext ? "primary" : "text-muted", font: isNext ? "bold" : "default" });
    row.add(mark.set({ width: 26, alignY: "middle" }));
    const texts = new qx.ui.container.Composite(new qx.ui.layout.VBox(2));
    texts.add(new qx.ui.basic.Label(title).set({ font: "bold" }));
    const line = new qx.ui.basic.Label(description).set({ textColor: "text-muted" });
    texts.add(line);
    row.add(texts, { flex: 1 });
    const labels = { completed: this.tr("Repeat"), stopped: this.tr("Continue") };
    const button = new qx.ui.form.Button(labels[state] ?? this.tr("Start")).set({
      appearance: isNext ? "primary-button" : "button",
      minWidth: 90,
      allowGrowY: false,
      alignY: "middle"
    });
    button.addListener("execute", () => this.fireDataEvent("start", id));
    row.add(button);
    row.addOwnedQxObject(line, "description");
    row.addOwnedQxObject(button, "start");
    return row;
  }

  /**
   * @param {string} label
   * @param {"forget"|"reset"} event
   * @returns {qx.ui.form.Button}
   */
  #createLink(label, event) {
    const button = new qx.ui.form.Button(label).set({ appearance: "flat-button", textColor: "link" });
    button.addListener("execute", () => this.fireEvent(event));
    return button;
  }
}
