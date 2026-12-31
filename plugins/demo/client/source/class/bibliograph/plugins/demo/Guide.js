/** The card together with the frame around the place that it is about. Both follow this place when it moves */
@qx.define.Class()
class Guide extends qx.core.Object {
  /** Pixels between the frame and what is in it */
  static DISTANCE = 3;

  /** @type {string|null} the side of the target on which the card is */
  #side = null;

  /** @type {{left: number, top: number}|null} */
  #place = null;

  /** @type {bibliograph.plugins.demo.Card} */
  #card;

  /** @type {qx.ui.core.Widget} */
  #frame;

  /** @type {qx.ui.core.Widget} */
  #notch;

  /** @type {string} what was drawn last */
  #drawn = "";

  /**
   * @param {bibliograph.plugins.demo.Card} card
   */
  constructor(card) {
    super();
    const { Z_INDEX } = bibliograph.plugins.demo.Card;
    const root = qx.core.Init.getApplication().getRoot();
    this.#card = card;
    this.#frame = new qx.ui.core.Widget().set({
      decorator: new qx.ui.decoration.Decorator().set({
        width: 2,
        color: "primary",
        radius: 5,
        shadowLength: 0,
        shadowSpreadRadius: 4,
        shadowColor: "background-selected-hovered"
      }),
      zIndex: Z_INDEX - 1,
      visibility: "excluded"
    });
    const line = { widthTop: 1, widthLeft: 1, colorTop: "primary", colorLeft: "primary" };
    this.#notch = new qx.ui.core.Widget().set({
      width: 12,
      height: 12,
      backgroundColor: "background",
      decorator: new qx.ui.decoration.Decorator().set(line),
      zIndex: Z_INDEX + 1,
      visibility: "excluded"
    });
    [this.#frame, this.#card, this.#notch].forEach(widget => root.add(widget, { left: 0, top: 0 }));
    // Clicks go to what is below
    [this.#frame, this.#notch].forEach(widget => widget.getContentElement().setStyle("pointerEvents", "none"));
  }

  /**
   * Shows the card beside an area
   *
   * @param {bibliograph.plugins.demo.api.Area|null} area null: the card stays where it is
   * @param {boolean} isMarked whether the frame is around the area
   */
  show(area, isMarked) {
    const card = this.#card;
    if (!card.isVisible()) {
      card.show();
      qx.ui.core.queue.Manager.flush();
    }
    const { width, height } = card.getBounds() ?? card.getSizeHint();
    const page = { width: window.innerWidth, height: window.innerHeight };
    const drawn = JSON.stringify([area, isMarked, width, height, page]);
    if (drawn === this.#drawn) {
      return;
    }
    this.#drawn = drawn;
    const { Places } = bibliograph.plugins.demo;
    if (area) {
      const place = Places.beside(area, { width, height }, page, this.#side);
      this.#side = place.side;
      this.#place = place;
    } else {
      const { left, top } = this.#place ?? { left: page.width, top: page.height };
      const limit = (value, size, whole) => Math.max(Places.MARGIN, Math.min(value, whole - size - 24));
      this.#place = { left: limit(left, width, page.width), top: limit(top, height, page.height), side: null, notch: 0 };
    }
    card.setLayoutProperties({ left: Math.round(this.#place.left), top: Math.round(this.#place.top) });
    this.#showNotch(this.#place, width, height);
    this.#showFrame(isMarked ? area : null);
  }

  /** Forgets on which side the card was, because it is about something else now */
  release() {
    this.#side = null;
    this.#drawn = "";
  }

  /** Hides everything */
  hide() {
    [this.#frame, this.#card, this.#notch].forEach(widget => widget.exclude());
    this.#place = null;
    this.release();
  }

  /**
   * @param {bibliograph.plugins.demo.api.Area|null} area
   */
  #showFrame(area) {
    const frame = this.#frame;
    frame.setVisibility(area ? "visible" : "excluded");
    if (area) {
      const { DISTANCE } = bibliograph.plugins.demo.Guide;
      // At the edge of the page, one side of the frame would be missing
      const [left, top] = [area.left, area.top].map(value => Math.max(2, Math.round(value - DISTANCE)));
      const right = Math.min(window.innerWidth - 2, Math.round(area.left + area.width + DISTANCE));
      const bottom = Math.min(window.innerHeight - 2, Math.round(area.top + area.height + DISTANCE));
      frame.setLayoutProperties({ left, top });
      frame.set({ width: right - left, height: bottom - top });
    }
  }

  /**
   * @param {{left: number, top: number, side: string|null, notch: number}} place
   * @param {number} width of the card
   * @param {number} height of the card
   */
  #showNotch({ left, top, side, notch }, width, height) {
    this.#notch.setVisibility(side ? "visible" : "excluded");
    // The middle of the notch is on the edge of the card, and its two lines point to the target
    const places = {
      right: { x: left, y: top + notch, angle: -45 },
      left: { x: left + width, y: top + notch, angle: 135 },
      below: { x: left + notch, y: top, angle: 45 },
      above: { x: left + notch, y: top + height, angle: 225 }
    };
    if (side) {
      const { x, y, angle } = places[side];
      this.#notch.setLayoutProperties({ left: Math.round(x - 6), top: Math.round(y - 6) });
      this.#notch.getContentElement().setStyle("transform", `rotate(${angle}deg)`);
    }
  }

  destruct() {
    [this.#frame, this.#card, this.#notch].forEach(widget => widget.destroy());
  }
}
