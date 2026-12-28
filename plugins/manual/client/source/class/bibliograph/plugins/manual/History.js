/**
 * The places that the user has visited, as in a browser.
 *
 * @typedef {{page: string, anchor: string, scrollTop: number|null}} Place `scrollTop` is known when the user has left it
 */
@qx.decorator.Class()
class History extends qx.core.Object {
  /** @type {Place[]} */
  #places = [];

  #index = -1;

  /** @returns {boolean} */
  get canGoBack() {
    return this.#index > 0;
  }

  /** @returns {boolean} */
  get canGoForward() {
    return this.#index < this.#places.length - 1;
  }

  /**
   * Adds a place after the present one. Those after it are forgotten.
   *
   * @param {string} page
   * @param {string} anchor
   */
  add(page, anchor) {
    const present = this.#places[this.#index];
    if (present?.page !== page || present.anchor !== anchor) {
      this.#places.splice(++this.#index, Infinity, { page, anchor, scrollTop: null });
    }
  }

  /**
   * Remembers where the user leaves the present place
   *
   * @param {number} scrollTop
   */
  leave(scrollTop) {
    if (this.#index >= 0) {
      this.#places[this.#index].scrollTop = scrollTop;
    }
  }

  /**
   * @param {number} steps -1 for back, 1 for forward
   * @returns {Place|null} the new place, or null if there is none
   */
  go(steps) {
    const place = this.#places[this.#index + steps] ?? null;
    if (place) {
      this.#index += steps;
    }
    return place;
  }
}
