/**
 * A field to choose one of many values, which are found by typing a part of their name. A button below the list lets the
 * user enter a value that is not there. Without options, it is a text field.
 *
 * Object IDs: `button` opens the list, and has the present choice as its label; below `popup`, there are `filter`, `list` and `own`;
 * `text` is the field for an own value.
 *
 * @typedef {{value: string, label: string, note?: string}} Option `note` is technical, and shown behind the label
 */
@qx.decorator.Class({ events: { changeValue: "qx.event.type.Data" } })
class ChoiceField extends qx.ui.container.Composite {
  /** Longer lists are cut, and filtering finds the rest */
  static MAX_SHOWN = 100;

  /** @type {Option[]} */
  #options = [];

  /** @type {boolean} whether the user enters a value that is not in the list */
  #isOwn = true;

  /** @type {boolean} whether the list is being filled, so that its selection means nothing */
  #isFilling = false;

  /** @type {qx.ui.popup.Popup|null} once it was opened */
  #popup = null;

  /** @type {string|qx.locale.LocalizedString} */
  #ownLabel;

  /**
   * @param {string} [example] shown in the empty text field
   */
  constructor(example = "") {
    super(new qx.ui.layout.VBox(4));
    this.#ownLabel = this.tr("Own value …");
    this.getQxObject("text").setPlaceholder(example);
    this.add(this.getQxObject("button"));
    this.add(this.getQxObject("text"));
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("button")
  openButton() {
    const button = new qx.ui.form.Button(null, "@BootstrapIcons/chevron-down/12").set({
      rich: true,
      iconPosition: "right",
      center: false,
      visibility: "excluded"
    });
    button.getChildControl("label").setAllowGrowX(true);
    button.getChildControl("label").setMinWidth(0);
    button.getContentElement().setAttribute("aria-haspopup", "listbox");
    button.addListener("execute", () => this.#open());
    return button;
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  text() {
    const field = new qx.ui.form.TextField().set({ liveUpdate: true });
    field.addListener("changeValue", () => this.fireDataEvent("changeValue", this.getValue()));
    return field;
  }

  /** @returns {qx.ui.popup.Popup} */
  @qx.decorator.Object()
  popup() {
    const popup = new qx.ui.popup.Popup(new qx.ui.layout.VBox(4)).set({ padding: 6, position: "bottom-left" });
    const filter = new qx.ui.form.TextField().set({ liveUpdate: true, placeholder: this.tr("Search") });
    const list = new qx.ui.form.List().set({ height: 240, selectionMode: "single" });
    list.addListener("changeSelection", event => {
      const [item] = event.getData();
      if (item && !this.#isFilling) {
        this.#choose(item.getModel());
      }
    });
    filter.addListener("changeValue", () => this.#fill());
    filter.addListener("keypress", event => {
      const key = event.getKeyIdentifier();
      if (key === "Escape") {
        // The window has to stay open
        event.stopPropagation();
        popup.hide();
        this.getQxObject("button").focus();
      } else if (key === "Enter") {
        event.stopPropagation();
        this.#choose(list.getChildren()[0]?.getModel() ?? null);
      }
    });
    const own = new qx.ui.form.Button(this.#ownLabel).set({ appearance: "flat-button", center: false });
    own.addListener("execute", () => this.#choose(null));
    popup.add(filter);
    popup.add(list);
    popup.add(own);
    popup.addOwnedQxObject(filter, "filter");
    popup.addOwnedQxObject(list, "list");
    popup.addOwnedQxObject(own, "own");
    return popup;
  }

  /**
   * @param {Option[]} options the likely ones first. Without any, there is only the text field
   */
  setOptions(options) {
    const value = this.getValue();
    this.#options = options;
    this.setValue(value);
  }

  /** @returns {string} */
  getValue() {
    return (this.getQxObject("text").getValue() ?? "").trim();
  }

  /**
   * @param {string} value
   */
  setValue(value) {
    // An empty value is one that has to be chosen or entered
    this.#isOwn = !this.#options.some(option => option.value === value);
    this.getQxObject("text").setValue(value);
    this.#show();
  }

  /**
   * Marks the field as wrong
   *
   * @param {boolean} isValid
   */
  setValid(isValid) {
    this.getQxObject("text").setValid(isValid);
    this.getQxObject("button").setTextColor(isValid ? null : "invalid");
  }

  /** @returns {boolean} whether the user can choose */
  hasOptions() {
    return this.#options.length > 0;
  }

  /** Shows the present value */
  #show() {
    const option = this.#isOwn ? null : this.#options.find(({ value }) => value === this.getValue());
    const button = this.getQxObject("button");
    button.setVisibility(this.hasOptions() ? "visible" : "excluded");
    button.setLabel(option ? this.#toHtml(option) : this.#ownLabel);
    this.getQxObject("text").setVisibility(option ? "excluded" : "visible");
  }

  /**
   * @param {Option} option
   * @returns {string}
   */
  #toHtml({ label, note }) {
    const escape = qx.bom.String.escape;
    // The label can be the note, if the server has no title for it
    return note && note !== label ? `${escape(label)} <code style="opacity: .7">${escape(note)}</code>` : escape(label);
  }

  /** Opens the list */
  #open() {
    const popup = this.getQxObject("popup");
    const button = this.getQxObject("button");
    this.#popup = popup;
    popup.setWidth(button.getBounds().width);
    popup.placeToWidget(button);
    popup.getQxObject("filter").setValue("");
    this.#fill();
    popup.show();
    popup.getQxObject("filter").focus();
  }

  /** Shows the options that contain all words of the filter */
  #fill() {
    const popup = this.getQxObject("popup");
    const list = popup.getQxObject("list");
    const words = (popup.getQxObject("filter").getValue() ?? "").toLowerCase().split(/\s+/).filter(Boolean);
    const found = this.#options.filter(({ label, note = "" }) => {
      const text = `${label} ${note}`.toLowerCase();
      return words.every(word => text.includes(word));
    });
    this.#isFilling = true;
    list.removeAll().forEach(item => item.destroy());
    found
      .slice(0, bibliograph.plugins.access_admin.ChoiceField.MAX_SHOWN)
      .forEach(option => list.add(new qx.ui.form.ListItem(this.#toHtml(option), null, option.value).set({ rich: true })));
    if (!this.#isOwn) {
      const selected = list.getChildren().find(item => item.getModel() === this.getValue());
      list.setSelection(selected ? [selected] : []);
    }
    this.#isFilling = false;
  }

  /**
   * @param {string|null} value null if the user wants to enter it
   */
  #choose(value) {
    this.getQxObject("popup").hide();
    this.#isOwn = value === null;
    if (value !== null) {
      this.getQxObject("text").setValue(value);
    }
    this.#show();
    this.getQxObject(value === null ? "text" : "button").focus();
  }

  /** @override the popup is in the root of the application, and not below this widget */
  destruct() {
    this.#popup?.destroy();
  }
}
