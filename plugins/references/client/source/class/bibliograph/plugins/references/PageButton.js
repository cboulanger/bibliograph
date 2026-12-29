/**
 * A button that shows a page of the editor. While the page is shown, there is another button in it that moves the page to a
 * browser window, with the object ID `detach`. While the page is there, a click brings that window to the front.
 */
@qx.define.Class({
  events: {
    /** The user wants to see the page in a browser window */
    detach: "qx.event.type.Event",

    /** The user wants to see the browser window that has the page */
    recall: "qx.event.type.Event"
  },
  include: [qx.locale.MTranslation]
})
class PageButton extends qx.ui.toolbar.RadioButton {
  /** @type {string} */
  #name;

  /** Whether the page is in a browser window */
  #isDetached = false;

  /**
   * @param {string} id of the page
   * @param {string} name of the page
   */
  constructor(id, name) {
    super(name);
    this.#name = name;
    this.setModel(id);
    this._add(this.getQxObject("detach"));
    this.addListener("changeValue", event => this.getQxObject("detach").setVisibility(event.getData() ? "visible" : "excluded"));
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  detach() {
    const text = this.tr("Open in a new window");
    const button = new qx.ui.form.Button(null, "@BootstrapIcons/box-arrow-up-right/12").set({
      appearance: "flat-button",
      padding: [2, 3],
      marginRight: -4,
      focusable: false,
      toolTipText: text,
      visibility: "excluded"
    });
    button.addListener("execute", () => this.fireEvent("detach"));
    return button;
  }

  /** @returns {string} the name of the page */
  getName() {
    return this.#name;
  }

  /**
   * Shows beside the name how much is on the page
   *
   * @param {number} number
   */
  showNumber(number) {
    this.setLabel(number ? `${this.#name} (${number})` : this.#name);
  }

  /** @returns {boolean} whether the page is in a browser window */
  isDetached() {
    return this.#isDetached;
  }

  /**
   * @param {boolean} isDetached
   */
  setDetached(isDetached) {
    this.#isDetached = isDetached;
    this.setToolTipText(isDetached ? this.tr("This page is in a window of its own. Click to see it.") : null);
  }

  // overridden. A second click must not deselect the button, although no page is selected while all are in browser windows
  _onExecute() {
    if (this.#isDetached) {
      this.fireEvent("recall");
    } else {
      this.setValue(true);
    }
  }
}
