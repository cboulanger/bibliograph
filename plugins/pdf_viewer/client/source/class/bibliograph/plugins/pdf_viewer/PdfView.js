/* global AbortController */
/**
 * Shows a PDF file, one page at a time.
 *
 * Object IDs: `toolbar` with `previous`, `page`, `pages`, `next`, `zoom-out`, `zoom`, `zoom-in`, `fit-width` and `fit-page`;
 * `message`; `canvas`.
 *
 * Keys: PageUp and PageDown, or the arrows to the left and right, turn the pages, Home and End go to the first and last one, and
 * `+`, `-` and `0` change the zoom.
 *
 * @ignore(AbortController)
 *
 * @typedef {bibliograph.plugins.references.Child} Child
 */
@qx.decorator.Class({ include: [qx.locale.MTranslation] })
class PdfView extends qx.ui.container.Composite {
  static #MIN_ZOOM = 0.1;
  static #MAX_ZOOM = 8;
  static #STEP = 1.25;

  /** Space around the page if its size follows that of the view */
  static #MARGIN = 8;

  /** @type {string|null} the file that is shown or loaded, by library and key */
  #shown = null;

  /** @type {AbortController|null} ends the loading */
  #loading = null;

  /** @type {bibliograph.plugins.pdf_viewer.PdfFile|null} */
  #file = null;

  #page = 1;
  #zoom = 1;

  /** @type {"width"|"page"|null} what the zoom follows */
  #fit = "width";

  /** Whether the program is changing the number of the page */
  #filling = false;

  constructor() {
    super(new qx.ui.layout.VBox());
    this.setFocusable(true);
    this.add(this.getQxObject("toolbar"));
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("canvas"), { flex: 1 });
    this.addListener("keypress", this.#onKey, this);
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.decorator.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    const own = (id, widget) => {
      toolbar.add(widget);
      toolbar.addOwnedQxObject(widget, id);
    };
    const button = (id, label, icon, execute) => {
      const widget = new qx.ui.toolbar.Button(label, `@BootstrapIcons/${icon}/16`).set({ showFeatures: "icon", toolTipText: label });
      widget.addListener("execute", execute);
      own(id, widget);
    };
    button("previous", this.tr("Previous page"), "chevron-left", () => this.#goTo(this.#page - 1));
    const page = new qx.ui.form.TextField().set({ width: 44, textAlign: "right", alignY: "middle", allowGrowY: false, toolTipText: this.tr("Page") });
    page.addListener("changeValue", () => {
      if (!this.#filling) {
        this.#goTo(Number.parseInt(page.getValue(), 10) || this.#page);
      }
    });
    page.addListener("keypress", event => {
      // They belong to the field, not to the page
      event.stopPropagation();
      if (event.getKeyIdentifier() === "Enter") {
        this.getQxObject("canvas").focus();
      }
    });
    own("page", page);
    own("pages", new qx.ui.basic.Label().set({ alignY: "middle", padding: [0, 4] }));
    button("next", this.tr("Next page"), "chevron-right", () => this.#goTo(this.#page + 1));
    toolbar.add(new qx.ui.toolbar.Separator());
    button("zoom-out", this.tr("Smaller"), "zoom-out", () => this.#zoomTo(this.#zoom / PdfView.#STEP));
    own("zoom", new qx.ui.basic.Label().set({ alignY: "middle", textAlign: "center", width: 44 }));
    button("zoom-in", this.tr("Larger"), "zoom-in", () => this.#zoomTo(this.#zoom * PdfView.#STEP));
    button("fit-width", this.tr("Fit to width"), "arrows", () => this.#setFit("width"));
    button("fit-page", this.tr("Whole page"), "arrows-fullscreen", () => this.#setFit("page"));
    return toolbar;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, padding: 10, visibility: "excluded" });
  }

  /** @returns {bibliograph.plugins.pdf_viewer.PageCanvas} */
  @qx.decorator.Object()
  canvas() {
    const canvas = new bibliograph.plugins.pdf_viewer.PageCanvas();
    canvas.addListener("zoom", event => {
      const { steps, x, y } = event.getData();
      this.#zoomTo(this.#zoom * PdfView.#STEP ** steps, { x, y });
    });
    canvas.addListener("resizeView", () => this.#fit && this.#draw());
    return canvas;
  }

  /**
   * Called for another file, and again when the item has changed
   *
   * @param {Child} child
   */
  showChild(child) {
    const id = `${child.getLibrary()}/${child.getKey()}`;
    if (id !== this.#shown) {
      this.#close();
      this.#shown = id;
      this.#open(child);
    }
  }

  /** @override */
  getFocusElement() {
    return this.getQxObject("canvas").getFocusElement();
  }

  /** @override */
  focus() {
    this.getQxObject("canvas").focus();
  }

  /** Called when it is not shown any more */
  finish() {
    this.#close();
  }

  /**
   * @param {Child} child
   * @returns {Promise<void>}
   */
  async #open(child) {
    const { signal } = (this.#loading = new AbortController());
    this.#page = 1;
    this.#fit = "width";
    this.#showMessage(this.tr("The file is being loaded …"));
    this.getQxObject("toolbar").setEnabled(false);
    try {
      const file = await bibliograph.plugins.pdf_viewer.PdfFile.open(await child.getFileAddress(), signal);
      if (signal.aborted) {
        file.close();
        return;
      }
      this.#file = file;
      this.getQxObject("toolbar").setEnabled(true);
      this.#showMessage("");
      await this.#draw();
    } catch (error) {
      if (!signal.aborted) {
        this.#showMessage(PdfView.#describe(error), true);
      }
    }
  }

  /** Forgets the file */
  #close() {
    this.#loading?.abort();
    this.#file?.close();
    this.#file = null;
    this.#shown = null;
    if (!this.isDisposed()) {
      this.getQxObject("canvas").show(null);
    }
  }

  /**
   * @param {number} number
   */
  #goTo(number) {
    if (!this.#file) {
      return;
    }
    const page = Math.min(Math.max(number, 1), this.#file.pages);
    const isOther = page !== this.#page;
    this.#page = page;
    this.#showNumbers();
    if (isOther) {
      this.getQxObject("canvas").scrollToStart();
      this.#draw();
    }
  }

  /**
   * @param {number} zoom
   * @param {{x: number, y: number}} [fixed] place in the view that stays where it is
   */
  #zoomTo(zoom, fixed) {
    this.#fit = null;
    this.#zoom = Math.min(Math.max(zoom, PdfView.#MIN_ZOOM), PdfView.#MAX_ZOOM);
    this.#draw(fixed);
  }

  /**
   * @param {"width"|"page"} fit
   */
  #setFit(fit) {
    this.#fit = fit;
    this.#draw();
  }

  /**
   * Shows the present page
   *
   * @param {{x: number, y: number}} [fixed]
   * @returns {Promise<void>}
   */
  async #draw(fixed) {
    const file = this.#file;
    const page = this.#page;
    const canvas = this.getQxObject("canvas");
    const view = canvas.getViewSize();
    if (!file || !view.width) {
      return; // It is drawn as soon as it has a size
    }
    try {
      const size = await file.measure(page);
      if (file !== this.#file || page !== this.#page) {
        return;
      }
      if (this.#fit) {
        const space = 2 * PdfView.#MARGIN;
        const [horizontal, vertical] = [(view.width - space) / size.width, (view.height - space) / size.height];
        // A vertical scroll bar takes space too
        const width = horizontal > vertical ? (view.width - space - qx.bom.element.Scroll.getScrollbarWidth()) / size.width : horizontal;
        const zoom = this.#fit === "page" ? Math.min(horizontal, vertical) : width;
        this.#zoom = Math.min(Math.max(zoom, PdfView.#MIN_ZOOM), PdfView.#MAX_ZOOM);
      }
      this.#showNumbers();
      canvas.setPageSize({ width: size.width * this.#zoom, height: size.height * this.#zoom }, fixed);
      const picture = await file.draw(page, this.#zoom, canvas.getDensity(), canvas.isInOtherWindow());
      if (picture && file === this.#file) {
        canvas.show(picture);
      }
    } catch (error) {
      if (file === this.#file) {
        this.#showMessage(PdfView.#describe(error), true);
      }
    }
  }

  /** Shows the number of the page and the zoom */
  #showNumbers() {
    const toolbar = this.getQxObject("toolbar");
    const { pages } = this.#file;
    this.#filling = true;
    toolbar.getQxObject("page").setValue(String(this.#page));
    this.#filling = false;
    toolbar.getQxObject("pages").setValue(`/ ${pages}`);
    toolbar.getQxObject("zoom").setValue(`${Math.round(this.#zoom * 100)} %`);
    toolbar.getQxObject("previous").setEnabled(this.#page > 1);
    toolbar.getQxObject("next").setEnabled(this.#page < pages);
  }

  /**
   * @param {qx.event.type.KeySequence} event
   */
  #onKey(event) {
    if (!this.#file || event.isCtrlOrCommandPressed() || event.isAltPressed()) {
      return;
    }
    const actions = {
      PageUp: () => this.#goTo(this.#page - 1),
      Left: () => this.#goTo(this.#page - 1),
      PageDown: () => this.#goTo(this.#page + 1),
      Right: () => this.#goTo(this.#page + 1),
      Home: () => this.#goTo(1),
      End: () => this.#goTo(this.#file.pages),
      "+": () => this.#zoomTo(this.#zoom * PdfView.#STEP),
      "-": () => this.#zoomTo(this.#zoom / PdfView.#STEP),
      0: () => this.#setFit("width")
    };
    const action = actions[event.getKeyIdentifier()];
    if (action) {
      event.preventDefault();
      action();
    }
  }

  /**
   * @param {string} text plain text
   * @param {boolean} [isError]
   */
  #showMessage(text, isError = false) {
    this.getQxObject("message").set({
      value: qx.bom.String.escape(String(text)),
      visibility: text ? "visible" : "excluded",
      textColor: isError ? "invalid" : null
    });
  }

  /**
   * @param {Error} error of PDF.js
   * @returns {string}
   */
  static #describe(error) {
    switch (error.name) {
      case "PasswordException":
        return qx.locale.Manager.tr("This file is protected with a password. Open it with the link above.");
      case "InvalidPDFException":
        return qx.locale.Manager.tr("This file is damaged, or no PDF file.");
      default:
        return qx.locale.Manager.tr("The file cannot be shown: %1", error.message);
    }
  }

  /** @override */
  destruct() {
    this.#close();
  }
}
