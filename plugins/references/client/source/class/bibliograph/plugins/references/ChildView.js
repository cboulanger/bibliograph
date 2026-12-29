/**
 * Shows one note or attachment with one of the viewers that plugins contribute, see `points.viewers` in
 * {@link bibliograph.plugins.references.api}.
 *
 * Object IDs: `toolbar` with `link`, which opens an attachment, `detach`, which opens a browser window, and a button with the ID of
 * each viewer if there is a choice; `message`; and the viewers with their IDs.
 *
 * @typedef {bibliograph.plugins.references.Child} Child
 * @typedef {qx.ui.core.Widget & {showChild: (child: Child) => void, finish?: () => void}} ViewerWidget
 * @typedef {{id: string, label: string, kind: "note"|"attachment", isEditor?: boolean,
 *   accepts: (child: Child) => boolean|string, create: () => ViewerWidget}} Viewer
 */
@qx.define.Class({
  events: {
    /** The user wants to see it in a browser window. The data is the ID of the viewer, or null */
    detach: "qx.event.type.Data"
  },
  include: [qx.locale.MTranslation]
})
class ChildView extends qx.ui.container.Composite {
  /** @type {Child|null} */
  #child = null;

  /** @type {Viewer[]} */
  #viewers = [];

  /** @type {Viewer|null} the one that is shown */
  #current = null;

  /** @type {Map<string, ViewerWidget>} by the ID of the viewer */
  #widgets = new Map();

  #stack = new qx.ui.container.Stack();
  #buttons = new qx.ui.form.RadioGroup();

  /** Whether the program is changing the buttons */
  #updating = false;

  /** Counts the addresses that were asked for, because an older one can arrive later */
  #requests = 0;

  /**
   * @param {boolean} canDetach whether there is a button for a browser window
   */
  constructor(canDetach) {
    super(new qx.ui.layout.VBox());
    this.set({ minWidth: 200, backgroundColor: "background" });
    this.add(this.getQxObject("toolbar"));
    this.add(this.getQxObject("message"));
    this.add(this.#stack, { flex: 1 });
    this.getQxObject("toolbar").getQxObject("detach").setVisibility(canDetach ? "visible" : "excluded");
    this.#buttons.addListener("changeSelection", event => {
      const [button] = event.getData();
      if (!this.#updating && button) {
        this.#change(this.#viewers.find(({ id }) => id === button.getModel()));
      }
    });
    this.showChild(null);
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.define.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    const link = new qx.ui.basic.Label().set({ rich: true, wrap: false, padding: 6, alignY: "middle", allowGrowX: true });
    toolbar.add(link, { flex: 1 });
    toolbar.addOwnedQxObject(link, "link");
    const text = this.tr("Open in a new window");
    const detach = new qx.ui.toolbar.Button(text, "@BootstrapIcons/box-arrow-up-right/16");
    detach.set({ showFeatures: "icon", toolTipText: text });
    detach.addListener("execute", () => this.fireDataEvent("detach", this.#current?.id ?? null));
    toolbar.add(detach);
    toolbar.addOwnedQxObject(detach, "detach");
    return toolbar;
  }

  /** @returns {qx.ui.basic.Label} why nothing is shown */
  @qx.define.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, padding: 10, textColor: "text-muted" });
  }

  /**
   * @param {Viewer[]} viewers what plugins contribute, in the order of preference
   */
  setViewers(viewers) {
    const toolbar = this.getQxObject("toolbar");
    const gone = this.#viewers.filter(viewer => !viewers.includes(viewer));
    if (gone.includes(this.#current)) {
      this.finish();
      this.#current = null;
    }
    this.#updating = true;
    for (const { id } of gone) {
      const button = toolbar.getQxObject(id);
      this.#buttons.remove(button);
      toolbar.removeOwnedQxObject(button);
      button.destroy();
      const widget = this.#widgets.get(id);
      if (widget) {
        this.#widgets.delete(id);
        this.removeOwnedQxObject(widget);
        widget.destroy();
      }
    }
    viewers.forEach((viewer, index) => {
      if (!this.#viewers.includes(viewer)) {
        const button = new qx.ui.toolbar.RadioButton(viewer.label);
        button.set({ model: viewer.id, showToolTipWhenDisabled: true });
        toolbar.addAt(button, index);
        toolbar.addOwnedQxObject(button, viewer.id);
        this.#buttons.add(button);
      }
    });
    this.#updating = false;
    this.#viewers = [...viewers];
    this.#refresh();
  }

  /**
   * @param {Child|null} child null: there is none
   * @param {object} [options]
   * @param {string} [options.message] what to show if there is none, plain text
   * @param {string} [options.viewer] ID of the viewer. By default, the first one that can show it
   * @param {boolean} [options.edit] starts with an editor, if there is one
   */
  showChild(child, { message = "", viewer, edit = false } = {}) {
    if (child !== this.#child) {
      this.finish();
      this.#child?.removeListener("change", this.#refresh, this);
      this.#child = child;
      this.#current = null;
      child?.addListener("change", this.#refresh, this);
    }
    if (child && (viewer || edit)) {
      const wanted = this.#viewers.find(each => (viewer ? each.id === viewer : each.isEditor) && this.#accepts(each) === true);
      if (wanted) {
        this.#change(wanted);
        if (edit) {
          this.focusViewer();
        }
      }
    }
    this.#refresh();
    if (!child) {
      this.#showMessage(message);
    }
  }

  /** @returns {Child|null} */
  getChild() {
    return this.#child;
  }

  /** Moves the focus to the viewer, if it can have it, as soon as it is visible */
  focusViewer() {
    const widget = this.#current && this.#widgets.get(this.#current.id);
    if (widget?.isFocusable()) {
      if (widget.isSeeable()) {
        widget.focus();
      } else {
        widget.addListenerOnce("appear", () => widget.focus());
      }
    }
  }

  /** Saves what the user has not finished. Call this before the view disappears */
  finish() {
    if (this.#current) {
      this.#widgets.get(this.#current.id)?.finish?.();
    }
  }

  /** Saves what the user is writing, and goes on showing the child. Viewers that change nothing keep their state */
  save() {
    if (this.#current?.isEditor) {
      this.finish();
    }
  }

  /**
   * @param {Viewer} viewer
   * @returns {boolean|string} whether it can show the child. A text tells why not
   */
  #accepts(viewer) {
    return viewer.kind === this.#child.getKind() && viewer.accepts(this.#child);
  }

  /**
   * Shows the child with another viewer
   *
   * @param {Viewer} viewer
   */
  #change(viewer) {
    if (viewer !== this.#current) {
      this.finish(); // This can already call `#refresh`
      this.#current = viewer;
      this.#refresh();
    }
  }

  /** Shows the present version of the child */
  #refresh() {
    const child = this.#child;
    const toolbar = this.getQxObject("toolbar");
    toolbar.setVisibility(child ? "visible" : "excluded");
    if (!child) {
      this.#stack.exclude();
      return;
    }
    const answers = new Map(this.#viewers.map(viewer => [viewer, this.#accepts(viewer)]));
    if (this.#current && answers.get(this.#current) !== true) {
      const { id } = this.#current;
      this.#current = null; // Before, because finishing can lead here again
      this.#widgets.get(id)?.finish?.();
    }
    this.#current ??= this.#viewers.find(viewer => answers.get(viewer) === true) ?? null;
    this.#showButtons(answers);
    this.#showLink();
    this.#stack.setVisibility(this.#current ? "visible" : "excluded");
    if (this.#current) {
      this.#showMessage("");
      const widget = this.#getWidget(this.#current);
      this.#stack.setSelection([widget]);
      widget.showChild(child);
    } else {
      this.#showMessage(this.#describe(child));
    }
  }

  /**
   * @param {Map<Viewer, boolean|string>} answers
   */
  #showButtons(answers) {
    const toolbar = this.getQxObject("toolbar");
    const hasChoice = [...answers.values()].filter(Boolean).length > 1;
    this.#updating = true;
    for (const [{ id }, answer] of answers) {
      const button = toolbar.getQxObject(id);
      button.set({
        visibility: hasChoice && answer ? "visible" : "excluded",
        enabled: answer === true,
        toolTipText: typeof answer === "boolean" ? null : answer
      });
    }
    if (this.#current) {
      this.#buttons.setSelection([toolbar.getQxObject(this.#current.id)]);
    }
    this.#updating = false;
  }

  /**
   * Shows the title, as a link if there is something to open
   *
   * @returns {Promise<void>}
   */
  async #showLink() {
    const child = this.#child;
    const number = ++this.#requests;
    const link = this.getQxObject("toolbar").getQxObject("link");
    if (child.getKind() === "note") {
      link.setValue("");
      return;
    }
    const text = qx.bom.String.escape(child.getTitle() || "–");
    const address = await child.getAddress().catch(() => null);
    if (number === this.#requests && !link.isDisposed()) {
      const href = qx.bom.String.escape(address ?? "");
      link.setValue(address ? `<a href="${href}" target="_blank" rel="noopener noreferrer" style="color: inherit">${text}</a>` : text);
    }
  }

  /**
   * @param {Child} child that no viewer can show
   * @returns {string}
   */
  #describe(child) {
    if (child.getKind() === "note") {
      return this.tr("There is no plugin that shows notes.");
    }
    if (child.getFileName()) {
      return this.tr("This kind of file cannot be shown here. Use the link above to open it.");
    }
    return this.tr("This attachment has no file here, only a link.");
  }

  /**
   * @param {Viewer} viewer
   * @returns {ViewerWidget} created when it is needed for the first time
   */
  #getWidget({ id, create }) {
    let widget = this.#widgets.get(id);
    if (!widget) {
      widget = create();
      this.#widgets.set(id, widget);
      this.#stack.add(widget);
      this.addOwnedQxObject(widget, id);
    }
    return widget;
  }

  /**
   * @param {string} text plain text
   */
  #showMessage(text) {
    this.getQxObject("message").set({ value: qx.bom.String.escape(String(text)), visibility: text ? "visible" : "excluded" });
  }
}
