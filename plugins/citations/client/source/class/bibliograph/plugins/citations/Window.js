/* global Blob */
/**
 * A window with a bibliography and the references for the text. Object IDs: `style`, `bibliography`, `references`,
 * `message`, `copy-bibliography`, `copy-references` and `close`, below `application/workspace/references/citations`.
 *
 * @typedef {{key: string, html: string, text: string, citation_html: string, citation_text: string}} Entry
 *
 * @ignore(Blob)
 */
@qx.decorator.Class({ name: "bibliograph.plugins.citations.Window" })
class Window extends qx.ui.window.DetachableWindow {
  #options;

  /** @type {PromiseWithResolvers<void>} */
  #closed = Promise.withResolvers();

  /** @type {Entry[]} */
  #entries = [];

  /** Counts the requests, because an older one can end later */
  #requests = 0;

  /**
   * @param {object} options
   * @param {Array<{id: string, title: string}>} options.styles
   * @param {string} options.style ID of the first one to show
   * @param {(style: string) => Promise<Entry[]>} options.format
   * @param {(style: string) => Promise<void>} options.remember stores the choice of the user
   */
  constructor(options) {
    super(qx.locale.Manager.tr("Cite"));
    this.#options = options;
    this.set({
      layout: new qx.ui.layout.VBox(8),
      modal: true,
      showMinimize: false,
      width: 700,
      height: 520,
      contentPadding: 10
    });
    const style = this.getQxObject("style");
    options.styles.forEach(({ id, title }) => style.add(new qx.ui.form.ListItem(title, null, id)));
    const first = style.getChildren().find(item => item.getModel() === options.style);
    if (first) {
      style.setSelection([first]);
    }
    style.addListener("changeSelection", () => {
      this.#show();
      this.#attempt(() => options.remember(this.#style()));
    });
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    row.add(new qx.ui.basic.Label(this.tr("Style")).set({ buddy: style }));
    row.add(style, { flex: 1 });
    this.add(row);
    this.add(new qx.ui.basic.Label(this.tr("Bibliography")));
    this.add(Window.#scroll(this.getQxObject("bibliography")), { flex: 3 });
    this.add(new qx.ui.basic.Label(this.tr("References in the text")));
    this.add(Window.#scroll(this.getQxObject("references")), { flex: 1 });
    this.add(this.getQxObject("message"));
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    ["copy-bibliography", "copy-references"].forEach(id => buttons.add(this.getQxObject(id)));
    buttons.add(new qx.ui.core.Spacer(), { flex: 1 });
    buttons.add(this.getQxObject("close"));
    this.add(buttons);

    this.addListener("appear", () => this.center());
    this.addListener("close", () => this.#closed.resolve());
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Escape") {
        this.close();
      }
    });
  }

  /**
   * Opens the window
   *
   * @returns {Promise<void>} when it was closed
   */
  untilClosed() {
    this.open();
    this.getQxObject("style").focus();
    this.#show();
    return this.#closed.promise;
  }

  /** @returns {qx.ui.form.SelectBox} */
  @qx.decorator.Object()
  style() {
    return new qx.ui.form.SelectBox();
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  bibliography() {
    return new qx.ui.basic.Label("").set({ rich: true, selectable: true, allowGrowX: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  references() {
    return new qx.ui.basic.Label("").set({ rich: true, selectable: true, allowGrowX: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label("");
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("copy-bibliography")
  copyBibliography() {
    return this.#button(this.tr("Copy bibliography"), () =>
      this.#copy(this.#entries.map(({ html }) => html), this.#entries.map(({ text }) => text))
    );
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("copy-references")
  copyReferences() {
    return this.#button(this.tr("Copy references"), () => {
      const html = this.#entries.map(entry => entry.citation_html);
      return this.#copy(html, this.#entries.map(entry => entry.citation_text));
    });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("close")
  closeButton() {
    return this.#button(this.tr("Close"), () => this.close());
  }

  /** @returns {string} ID of the selected style */
  #style() {
    return this.getQxObject("style").getSelection()[0]?.getModel();
  }

  /**
   * Formats the items in the selected style
   *
   * @returns {Promise<void>}
   */
  async #show() {
    const number = ++this.#requests;
    const buttons = ["copy-bibliography", "copy-references"].map(id => this.getQxObject(id));
    buttons.forEach(button => button.setEnabled(false));
    this.#report(this.tr("Loading …"));
    await this.#attempt(async () => {
      const entries = await this.#options.format(this.#style());
      if (number !== this.#requests || this.isDisposed()) {
        return;
      }
      this.#entries = entries;
      // The server has escaped everything that comes from the items
      this.getQxObject("bibliography").setValue(Window.#paragraphs(entries.map(({ html }) => html)));
      this.getQxObject("references").setValue(Window.#paragraphs(entries.map(entry => entry.citation_html)));
      buttons.forEach(button => button.setEnabled(entries.length > 0));
      this.#report(entries.length ? "" : this.tr("There is nothing to cite."));
    });
  }

  /**
   * Copies formatted text, and plain text for programs that know nothing else
   *
   * @param {string[]} html
   * @param {string[]} text
   * @returns {Promise<void>}
   */
  async #copy(html, text) {
    // The content can be in a native window of its own, and only the window with the focus may use the clipboard
    const { document, navigator, ClipboardItem } = qx.dom.Node.getWindow(this.getQxObject("message").getContentElement().getDomElement());
    const formats = { "text/html": Window.#paragraphs(html), "text/plain": text.join("\n") };
    if (navigator.clipboard?.write) {
      const blobs = Object.entries(formats).map(([type, content]) => [type, new Blob([content], { type })]);
      await navigator.clipboard.write([new ClipboardItem(Object.fromEntries(blobs))]);
    } else {
      // Browsers offer the clipboard only for addresses with HTTPS
      const fill = event => {
        event.preventDefault();
        Object.entries(formats).forEach(([type, content]) => event.clipboardData.setData(type, content));
      };
      document.addEventListener("copy", fill, { capture: true, once: true });
      const done = document.execCommand("copy");
      document.removeEventListener("copy", fill, { capture: true });
      if (!done) {
        throw new Error(this.tr("The browser does not allow this. Please select the text and copy it.").toString());
      }
    }
    this.#report(this.tr("Copied."));
  }

  /**
   * @param {string} label
   * @param {() => unknown} execute may be asynchronous
   * @returns {qx.ui.form.Button}
   */
  #button(label, execute) {
    const button = new qx.ui.form.Button(label);
    button.addListener("execute", () => this.#attempt(execute));
    return button;
  }

  /**
   * Runs something and shows errors in the window
   *
   * @param {() => unknown} run
   * @returns {Promise<void>}
   */
  async #attempt(run) {
    try {
      await run();
    } catch (error) {
      this.#report(error.message, true);
    }
  }

  /**
   * @param {string} text
   * @param {boolean} [isError]
   */
  #report(text, isError = false) {
    if (!this.isDisposed()) {
      this.getQxObject("message").set({ value: text, textColor: isError ? "invalid" : null });
    }
  }

  /**
   * @param {string[]} parts HTML
   * @returns {string}
   */
  static #paragraphs(parts) {
    return parts.map(part => `<p style="margin: 0 0 0.6em 0">${part}</p>`).join("");
  }

  /**
   * @param {qx.ui.core.Widget} content
   * @returns {qx.ui.container.Scroll}
   */
  static #scroll(content) {
    return new qx.ui.container.Scroll(content).set({ decorator: "main", contentPadding: 8 });
  }
}
