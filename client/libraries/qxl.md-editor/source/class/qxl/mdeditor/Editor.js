/**
 * An editor for Markdown: a text field with buttons above it, and a preview.
 *
 * It can be used like a text field, with `getValue`, `setValue` and the event `changeValue`, which is fired when the user leaves the
 * text. The browser's own undo also works for changes by the buttons.
 *
 * Object IDs: `toolbar` with `bold`, `italic`, `strike`, `heading`, `bullets`, `numbers`, `quote`, `code`, `link` and `preview`; `text`;
 * `result`.
 *
 * Keys: Ctrl or Cmd with B, I and K for bold, italic and links. Enter continues a list.
 */
qx.Class.define("qxl.mdeditor.Editor", {
  extend: qx.ui.core.Widget,
  implement: [qx.ui.form.IStringForm, qx.ui.form.IForm],
  include: [qx.ui.form.MForm, qx.locale.MTranslation],

  /**
   * @param icons {Map?} icons of the buttons, by their IDs. Buttons without one show a short text
   */
  construct(icons = {}) {
    super();
    this.__icons = icons;
    this._setLayout(new qx.ui.layout.VBox());
    this._add(this.getQxObject("toolbar"));
    this._add(this.getQxObject("text"), { flex: 1 });
    this._add(this.getQxObject("result"), { flex: 1 });
    // Only now, because this already uses the buttons
    const preview = this.getQxObject("toolbar").getQxObject("preview");
    preview.bind("value", this, "preview");
    this.bind("preview", preview, "value");
  },

  events: {
    /** The user has changed the text and left it, or `setValue` was called */
    changeValue: "qx.event.type.Data"
  },

  properties: {
    /** Whether the result is shown instead of the text */
    preview: {
      check: "Boolean",
      init: false,
      event: "changePreview",
      apply: "_applyPreview"
    },

    // overridden
    focusable: {
      refine: true,
      init: true
    }
  },

  objects: {
    /** @return {qx.ui.toolbar.ToolBar} */
    toolbar() {
      const toolbar = new qx.ui.toolbar.ToolBar();
      const mark = sign => (text, start, end) => qxl.mdeditor.Text.toggleMark(text, start, end, sign);
      const prefix = sign => (text, start, end) => qxl.mdeditor.Text.togglePrefix(text, start, end, sign);
      const buttons = [
        ["bold", "B", this.tr("Bold"), mark("**")],
        ["italic", "I", this.tr("Italic"), mark("*")],
        ["strike", "S", this.tr("Struck out"), mark("~~")],
        ["heading", "H", this.tr("Heading"), (text, start) => qxl.mdeditor.Text.changeHeading(text, start)],
        ["bullets", "•", this.tr("List"), prefix("- ")],
        ["numbers", "1.", this.tr("Numbered list"), prefix("1. ")],
        ["quote", "❝", this.tr("Quotation"), prefix("> ")],
        ["code", "<>", this.tr("Code"), mark("`")],
        ["link", "🔗", this.tr("Link"), (text, start, end) => qxl.mdeditor.Text.insertLink(text, start, end)]
      ];
      for (const [id, sign, label, change] of buttons) {
        const button = this.__setUpButton(new qx.ui.toolbar.Button(), id, sign, label);
        button.addListener("execute", () => this.__edit(change));
        toolbar.add(button);
        toolbar.addOwnedQxObject(button, id);
      }
      toolbar.addSpacer();
      const preview = this.__setUpButton(new qx.ui.toolbar.CheckBox(), "preview", "👁", this.tr("Preview"));
      toolbar.add(preview);
      toolbar.addOwnedQxObject(preview, "preview");
      return toolbar;
    },

    /** @return {qx.ui.form.TextArea} */
    text() {
      const text = new qx.ui.form.TextArea().set({ minHeight: 60 });
      text.addListener("changeValue", e => this.fireDataEvent("changeValue", e.getData(), e.getOldData()));
      text.addListener("keypress", this.__onKeyPress, this);
      text.addListener("keydown", this.__onKeyDown, this);
      return text;
    },

    /** @return {qx.ui.container.Scroll} */
    result() {
      this.__html = new qx.ui.embed.Html().set({ selectable: true, padding: 10 });
      return new qx.ui.container.Scroll(this.__html).set({ visibility: "excluded" });
    }
  },

  members: {
    __icons: null,

    /** @type {qx.ui.embed.Html} */
    __html: null,

    /** @return {String} Markdown */
    getValue() {
      return this.getQxObject("text").getValue() ?? "";
    },

    /**
     * @param value {String|null} Markdown
     */
    setValue(value) {
      this.getQxObject("text").setValue(value ?? "");
      this.__showResult();
    },

    /** Removes the text */
    resetValue() {
      this.setValue("");
    },

    // overridden
    getFocusElement() {
      return this.getQxObject("text").getFocusElement();
    },

    // overridden
    focus() {
      this.getQxObject("text").focus();
    },

    /** @return {String} the text as HTML */
    getHtml() {
      return qxl.mdeditor.Html.fromMarkdown(this.getValue());
    },

    // property apply
    _applyPreview(value) {
      this.getQxObject("text").setVisibility(value ? "excluded" : "visible");
      this.getQxObject("result").setVisibility(value ? "visible" : "excluded");
      const toolbar = this.getQxObject("toolbar");
      toolbar.getOwnedQxObjects().forEach(button => button.setEnabled(!value || button === toolbar.getQxObject("preview")));
      this.__showResult();
    },

    /** Shows the present text in the preview */
    __showResult() {
      if (this.isPreview()) {
        this.getQxObject("result");
        this.__html.setHtml(qxl.mdeditor.Html.toPreview(this.getValue()));
      }
    },

    /**
     * @param button {qx.ui.form.Button}
     * @param id {String}
     * @param sign {String} shown if there is no icon
     * @param label {String}
     * @return {qx.ui.form.Button}
     */
    __setUpButton(button, id, sign, label) {
      const icon = this.__icons[id] ?? null;
      // The text keeps the focus, and with it the selection
      return button.set({ label: icon ? label : sign, icon, showFeatures: icon ? "icon" : "label", toolTipText: label, focusable: false, keepFocus: true });
    },

    /**
     * Changes the text at the selection
     *
     * @param change {Function} see `qxl.mdeditor.Text`
     * @return {Boolean} whether something was changed
     */
    __edit(change) {
      const element = this.getQxObject("text").getContentElement().getDomElement();
      if (!element || !this.getQxObject("text").isEnabled()) {
        return false;
      }
      element.focus();
      const edit = change(element.value, element.selectionStart, element.selectionEnd);
      if (!edit) {
        return false;
      }
      element.setSelectionRange(edit.from, edit.to);
      // Only this way can the browser undo it. It is deprecated, but all browsers have it, and there is no other way
      const command = edit.insert ? "insertText" : "delete";
      const isNothing = !edit.insert && edit.from === edit.to;
      if (!isNothing && !element.ownerDocument.execCommand(command, false, edit.insert)) {
        element.setRangeText(edit.insert, edit.from, edit.to, "end");
      }
      element.setSelectionRange(edit.start, edit.end);
      return true;
    },

    /**
     * @param e {qx.event.type.KeySequence}
     */
    __onKeyPress(e) {
      if (e.getKeyIdentifier() === "Enter" && e.getModifiers() === 0) {
        if (this.__edit((text, start, end) => qxl.mdeditor.Text.continueList(text, start, end))) {
          e.preventDefault();
        }
      }
    },

    /**
     * @param e {qx.event.type.KeySequence}
     */
    __onKeyDown(e) {
      const button = { B: "bold", I: "italic", K: "link" }[e.getKeyIdentifier()];
      if (button && e.isCtrlOrCommandPressed() && !e.isShiftPressed() && !e.isAltPressed()) {
        e.preventDefault();
        this.getQxObject("toolbar").getQxObject(button).execute();
      }
    }
  },

  destruct() {
    this.__html = null;
  }
});
