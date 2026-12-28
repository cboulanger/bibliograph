/**
 * A line that leads to a place, with the way to it as breadcrumbs. The whole line is one link, also for the keyboard. The place
 * that is open is highlighted and leads nowhere.
 *
 * Object IDs: `note`.
 */
@qx.decorator.Class({ events: { open: "qx.event.type.Event" } })
class LocationLine extends qx.ui.container.Composite {
  /** @type {qx.ui.basic.Image} */
  #icon;

  /** @type {qx.ui.basic.Label} */
  #label;

  /** @type {string} */
  #hint;

  #isCurrent = false;

  /**
   * @param {object} options
   * @param {string} options.icon
   * @param {string[]} options.path names from the top to the place. Plain texts
   * @param {string} [options.hint] what else there is to say
   */
  constructor({ icon, path, hint = "" }) {
    super(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    this.#hint = hint;
    this.set({ padding: [4, 10, 4, 28], focusable: true });
    const names = path.map(name => qx.bom.String.escape(name));
    const last = names.pop();
    const text = [...names, `<b>${last}</b>`].join(" › ");
    this.#icon = new qx.ui.basic.Image(icon).set({ alignY: "middle" });
    this.#label = new qx.ui.basic.Label(text).set({ rich: true, alignY: "middle" });
    this.add(this.#icon);
    this.add(this.#label, { flex: 1 });
    this.add(this.getQxObject("note"));
    this.getContentElement().setAttribute("role", "link");
    this.addListener("tap", () => this.#open());
    this.addListener("keypress", event => {
      if (["Enter", "Space"].includes(event.getKeyIdentifier())) {
        event.preventDefault();
        this.#open();
      }
    });
    this.addListener("pointerover", () => this.#highlight(true));
    this.addListener("pointerout", () => this.#highlight(false));
    this.setCurrent(false, "");
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  note() {
    return new qx.ui.basic.Label().set({ alignY: "middle", font: "small" });
  }

  /**
   * @param {boolean} isCurrent whether the table shows this place
   * @param {string} text that tells this
   */
  setCurrent(isCurrent, text) {
    this.#isCurrent = isCurrent;
    const note = [this.#hint, isCurrent && text].filter(Boolean).join(". ");
    this.getQxObject("note").set({
      value: note,
      visibility: note ? "visible" : "excluded",
      textColor: isCurrent ? "text-selected" : "text-muted"
    });
    const color = isCurrent ? "text-selected" : "link";
    this.#icon.setTextColor(color);
    this.#label.setTextColor(color);
    this.setCursor(isCurrent ? "default" : "pointer");
    this.getContentElement().setAttribute("aria-current", isCurrent ? "location" : null);
    this.#highlight(false);
  }

  /**
   * @param {boolean} isHovered
   */
  #highlight(isHovered) {
    this.setBackgroundColor(this.#isCurrent ? "background-selected" : isHovered ? "background-hovered" : null);
  }

  /** Tells that the user wants to go there */
  #open() {
    if (!this.#isCurrent) {
      this.fireEvent("open");
    }
  }
}
