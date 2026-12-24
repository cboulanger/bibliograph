/**
 * Remembers how to undo what a plugin has added. When the scope closes, everything is undone, the latest first.
 *
 * @ignore(AbortController)
 */
@qx.decorator.Class({ name: "bibliograph.runtime.Scope" })
class Scope {
  /** @type {Array<() => unknown>} */
  #undo = [];

  #controller = new AbortController();

  /** @returns {AbortSignal} fires when the scope closes, for example to end requests */
  get signal() {
    return this.#controller.signal;
  }

  /**
   * Adds a function that runs when the scope closes, or at once if it is closed already.
   *
   * @param {() => unknown} undo may be asynchronous
   */
  add(undo) {
    if (this.signal.aborted) {
      undo();
    } else {
      this.#undo.push(undo);
    }
  }

  /**
   * Undoes everything.
   *
   * @param {(error: Error) => void} report receives errors. They do not keep the rest from being undone
   * @returns {Promise<void>}
   */
  async close(report) {
    this.#controller.abort();
    for (const undo of this.#undo.splice(0).reverse()) {
      try {
        await undo();
      } catch (error) {
        report(error);
      }
    }
  }
}
