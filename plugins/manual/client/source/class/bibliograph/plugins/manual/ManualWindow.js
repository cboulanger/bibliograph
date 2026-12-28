/**
 * The window with the manual. Object IDs: `back`, `forward`, `search`, `version`, `contents`, `results`, `nothing`, `page`, `plugin`,
 * `source`, `edit` and `panes`.
 *
 * Events:
 *
 * - `openPage`: the user wants to see a page, `{page, anchor}`. `isResult` tells whether a search has found it
 * - `go`: the user wants to go back (-1) or forward (1)
 * - `find`: the user has entered a text to search for
 * - `copy`: the user wants a text in the clipboard, `{text}` or `{anchor}` for the address of a heading
 */
@qx.decorator.Class({
  events: {
    openPage: "qx.event.type.Data",
    go: "qx.event.type.Data",
    find: "qx.event.type.Data",
    copy: "qx.event.type.Data"
  }
})
class ManualWindow extends bibliograph.Window {
  /** Milliseconds without a key before the search begins */
  static DELAY = 200;

  /** @type {string} what the label of the version copies */
  #version = "";

  /** @type {number} */
  #timer = 0;

  constructor() {
    super(qx.locale.Manager.tr("Manual"), "@BootstrapIcons/question-circle/16");
    this.set({
      layout: new qx.ui.layout.VBox(8),
      width: 900,
      height: 640,
      showMinimize: false,
      contentPadding: 10
    });
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(5).set({ alignY: "middle" }));
    row.add(this.getQxObject("back"));
    row.add(this.getQxObject("forward"));
    row.add(this.getQxObject("search"), { flex: 1 });
    row.add(this.getQxObject("version"));
    this.add(row);
    this.add(this.getQxObject("panes"), { flex: 1 });
    this.addListener("keypress", event => this.#onKeyPress(event));
    this.addListener("appear", () => this.getQxObject("search").focus());
    ["detach", "attach"].forEach(type => this.addListener(type, () => this.getQxObject("page").restoreScrollTop()));
  }

  /** Stops what waits */
  destruct() {
    window.clearTimeout(this.#timer);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  back() {
    return this.#createStep(this.tr("Back"), "arrow-left", -1);
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  forward() {
    return this.#createStep(this.tr("Forward"), "arrow-right", 1);
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  search() {
    const field = new qx.ui.form.TextField().set({ placeholder: this.tr("Search in the manual"), liveUpdate: true, maxLength: 200 });
    field.addListener("changeValue", event => this.#search(event.getData() ?? ""));
    field.addListener("keypress", event => {
      const results = this.getQxObject("results");
      if (!this.#isSearching() || !["Down", "Enter"].includes(event.getKeyIdentifier())) {
        return;
      }
      event.stop();
      results.selectNext();
      if (event.getKeyIdentifier() === "Down") {
        results.focus();
      }
    });
    return field;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  version() {
    const button = new qx.ui.form.Button().set({ appearance: "label", cursor: "pointer", toolTipText: this.tr("Copy the version") });
    button.addListener("execute", () => this.fireDataEvent("copy", { text: this.#version }));
    return button;
  }

  /** @returns {qx.ui.splitpane.Pane} */
  @qx.decorator.Object()
  panes() {
    const panes = new qx.ui.splitpane.Pane("horizontal").set({ decorator: null });
    const left = new qx.ui.container.Composite(new qx.ui.layout.Grow()).set({ minWidth: 150, width: 260 });
    ["contents", "results", "nothing"].forEach(id => left.add(this.getQxObject(id)));
    const right = new qx.ui.container.Composite(new qx.ui.layout.VBox(8)).set({ paddingLeft: 10, minWidth: 200 });
    right.add(this.getQxObject("page"), { flex: 1 });
    const foot = new qx.ui.container.Composite(new qx.ui.layout.HBox(15).set({ alignY: "middle" }));
    foot.add(this.getQxObject("plugin"), { flex: 1 });
    foot.add(this.getQxObject("source"));
    foot.add(this.getQxObject("edit"));
    right.add(foot);
    panes.add(left, 3);
    panes.add(right, 7);
    return panes;
  }

  /** @returns {bibliograph.plugins.manual.ContentsTree} */
  @qx.decorator.Object()
  contents() {
    const tree = new bibliograph.plugins.manual.ContentsTree();
    tree.addListener("openPage", event => this.fireDataEvent("openPage", event.getData()));
    return tree;
  }

  /** @returns {bibliograph.plugins.manual.ResultsList} */
  @qx.decorator.Object()
  results() {
    const list = new bibliograph.plugins.manual.ResultsList();
    list.exclude();
    list.addListener("openPage", event => this.fireDataEvent("openPage", { ...event.getData(), isResult: true }));
    list.addListener("leave", () => this.getQxObject("search").focus());
    return list;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  nothing() {
    return new qx.ui.basic.Label(this.tr("Nothing found. All words have to occur in a section.")).set({
      rich: true,
      wrap: true,
      padding: 10,
      visibility: "excluded"
    });
  }

  /** @returns {bibliograph.plugins.manual.PageView} */
  @qx.decorator.Object()
  page() {
    const view = new bibliograph.plugins.manual.PageView();
    view.addListener("openPage", event => this.fireDataEvent("openPage", event.getData()));
    view.addListener("copyAddress", event => this.fireDataEvent("copy", { anchor: event.getData() }));
    view.addListener("changeSection", event => this.getQxObject("contents").showSection(event.getData()));
    return view;
  }

  /** @returns {qx.ui.basic.Label} the plugin that the page describes */
  @qx.decorator.Object()
  plugin() {
    return new qx.ui.basic.Label().set({ textColor: "text-disabled", allowGrowX: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  source() {
    return new qx.ui.basic.Label().set({ rich: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  edit() {
    return new qx.ui.basic.Label().set({ rich: true });
  }

  /**
   * @param {{number: string, commit: string, date: string}} version
   * @param {bibliograph.plugins.manual.ContentsTree.PageInfo[]} pages
   */
  showContents({ number, commit, date }, pages) {
    this.#version = [`Bibliograph ${number}`, commit, date].filter(Boolean).join(", ");
    this.getQxObject("version").setLabel(date ? this.tr("Version %1, %2", number, date) : this.tr("Version %1, development copy", number));
    this.getQxObject("contents").showPages(pages);
  }

  /**
   * @param {bibliograph.plugins.manual.PageView.PageContent} content
   * @param {string[]} words to highlight
   * @param {(path: string) => string} getImage returns the address of an image
   */
  showPage(content, words, getImage) {
    const { path, title, headings, plugin, source, edit } = content;
    this.setCaption(this.tr("%1 – Manual", title));
    this.getQxObject("contents").showOpenPage(path, headings);
    this.getQxObject("page").showPage(content, words, getImage);
    const text = plugin?.is_running ? this.tr("Plugin “%1”, version %2", plugin.name, plugin.version) : this.tr("This plugin is switched off.");
    this.getQxObject("plugin").setValue(plugin ? text : "");
    this.#showLink("source", this.tr("Show on GitHub"), source);
    this.#showLink("edit", this.tr("Suggest a change"), edit);
  }

  /**
   * @param {boolean} canGoBack
   * @param {boolean} canGoForward
   */
  showSteps(canGoBack, canGoForward) {
    this.getQxObject("back").setEnabled(canGoBack);
    this.getQxObject("forward").setEnabled(canGoForward);
  }

  /**
   * Shows what was found, if the user has not deleted the text meanwhile
   *
   * @param {bibliograph.plugins.manual.ResultsList.FoundSection[]} sections
   * @param {string[]} words
   */
  showResults(sections, words) {
    if (this.#isSearching()) {
      this.getQxObject("results").showSections(sections, words);
      this.#showLeft(sections.length ? "results" : "nothing");
    }
  }

  /**
   * @param {"contents"|"results"|"nothing"} id
   */
  #showLeft(id) {
    ["contents", "results", "nothing"].forEach(each => this.getQxObject(each).setVisibility(each === id ? "visible" : "excluded"));
  }

  /** @returns {boolean} */
  #isSearching() {
    return Boolean(this.getQxObject("search").getValue()?.trim());
  }

  /**
   * @param {string} text
   */
  #search(text) {
    window.clearTimeout(this.#timer);
    if (text.trim()) {
      this.#timer = window.setTimeout(() => this.fireDataEvent("find", text.trim()), ManualWindow.DELAY);
    } else {
      this.#showLeft("contents");
    }
  }

  /**
   * Escape ends the search, Alt with an arrow goes back and forward, as in a browser
   *
   * @param {qx.event.type.KeySequence} event
   */
  #onKeyPress(event) {
    const key = event.getKeyIdentifier();
    if (key === "Escape" && this.#isSearching()) {
      event.stop();
      this.getQxObject("search").resetValue();
      this.getQxObject("search").focus();
    } else if (event.isAltPressed() && ["Left", "Right"].includes(key)) {
      event.stop();
      this.fireDataEvent("go", key === "Left" ? -1 : 1);
    }
  }

  /**
   * @param {string} id
   * @param {qx.locale.LocalizedString} text
   * @param {string} address
   */
  #showLink(id, text, address) {
    const { escape } = qx.bom.String;
    const style = "color: inherit; text-decoration: underline";
    const link = `<a href="${escape(address)}" target="_blank" rel="noopener noreferrer" style="${style}">${escape(String(text))}</a>`;
    this.getQxObject(id).set({ value: link, visibility: /^https:/.test(address) ? "visible" : "excluded" });
  }

  /**
   * @param {qx.locale.LocalizedString} toolTipText
   * @param {string} icon
   * @param {number} steps
   * @returns {qx.ui.form.Button}
   */
  #createStep(toolTipText, icon, steps) {
    const button = new qx.ui.form.Button(null, `@BootstrapIcons/${icon}/16`).set({ toolTipText, enabled: false });
    button.addListener("execute", () => this.fireDataEvent("go", steps));
    return button;
  }
}
