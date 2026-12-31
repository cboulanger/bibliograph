/**
 * Finds out where something is in the page, and where the card fits beside it.
 *
 * @typedef {bibliograph.plugins.demo.api.Area} Area
 */
@qx.define.Class({ type: "static" })
class Places {
  /** Pixels between a target and the card */
  static GAP = 16;

  /** Pixels between the card and the edge of the page */
  static MARGIN = 8;

  /**
   * The last part of a target that can be seen
   *
   * @param {bibliograph.plugins.demo.api.Target} target
   * @returns {Area|"elsewhere"|null} "elsewhere" if it is in another browser window, null if it cannot be seen
   */
  static find(target) {
    const { Places } = bibliograph.plugins.demo;
    for (const entry of [...target].reverse()) {
      const area = typeof entry === "string" ? Places.#ofWidget(entry) : entry;
      if (area) {
        return area;
      }
    }
    return null;
  }

  /**
   * Where the card is, and at which edge of it the notch
   *
   * @param {Area} area what it is about
   * @param {{width: number, height: number}} card
   * @param {{width: number, height: number}} page
   * @param {string|null} [last] the side on which the card is now, and stays if it fits there
   * @returns {{left: number, top: number, side: "right"|"left"|"below"|"above"|null, notch: number}} the side of the area on
   *   which the card is, null if there is no space beside it. `notch` is the place along the edge
   */
  static beside(area, card, page, last = null) {
    const { GAP, MARGIN } = bibliograph.plugins.demo.Places;
    const clamp = (value, size, whole) => Math.max(MARGIN, Math.min(value, whole - size - MARGIN));
    const [middleX, middleY] = [area.left + area.width / 2, area.top + area.height / 2];
    const top = clamp(middleY - 40, card.height, page.height);
    const left = clamp(middleX - 60, card.width, page.width);
    const places = {
      right: { left: area.left + area.width + GAP, top },
      left: { left: area.left - GAP - card.width, top },
      below: { left, top: area.top + area.height + GAP },
      above: { left, top: area.top - GAP - card.height }
    };
    const fits = side =>
      places[side].left >= MARGIN &&
      places[side].top >= MARGIN &&
      places[side].left + card.width + MARGIN <= page.width &&
      places[side].top + card.height + MARGIN <= page.height;
    // Below a wide area, the card would be far from where the user looks, but beside it there is no space then
    const side = [last, "right", "below", "left", "above"].find(each => each && fits(each)) ?? null;
    if (!side) {
      return { left: page.width - card.width - 24, top: page.height - card.height - 24, side, notch: 0 };
    }
    const isBeside = side === "left" || side === "right";
    const [start, size] = isBeside ? [places[side].top, card.height] : [places[side].left, card.width];
    const notch = Math.max(16, Math.min((isBeside ? middleY : middleX) - start, size - 16));
    return { left: places[side].left, top: places[side].top, side, notch };
  }

  /**
   * @param {string} id object ID
   * @returns {Area|"elsewhere"|null}
   */
  static #ofWidget(id) {
    const element = qx.core.Id.getQxObject(id)?.getContentElement?.()?.getDomElement();
    if (!element?.isConnected || !element.offsetWidth) {
      return null;
    }
    if (element.ownerDocument !== document) {
      return "elsewhere";
    }
    let { left, top, right, bottom } = element.getBoundingClientRect();
    // What is scrolled out of sight cannot be seen
    for (let parent = element.parentElement; parent && parent !== document.body; parent = parent.parentElement) {
      if (window.getComputedStyle(parent).overflowY !== "visible") {
        const outer = parent.getBoundingClientRect();
        [left, top] = [Math.max(left, outer.left), Math.max(top, outer.top)];
        [right, bottom] = [Math.min(right, outer.right), Math.min(bottom, outer.bottom)];
      }
    }
    return right - left > 4 && bottom - top > 4 ? { left, top, width: right - left, height: bottom - top } : null;
  }
}
