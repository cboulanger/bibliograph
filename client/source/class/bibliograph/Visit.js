/**
 * A visit of the user to another web site in a second window, from the first click to the answer that the server receives.
 * On the server, `SiteVisits` belongs to it. The plugin calls `check()` when the server reports that there is an answer, and
 * when the connection with the server is back.
 *
 * The plugin decides what else is in `Progress`.
 *
 * @typedef {{id: string, address: string}} Started
 * @typedef {{state: "waiting"|"done"|"question"|"failed", message: string} & Record<string, unknown>} Progress
 */
@qx.define.Class()
class Visit extends qx.core.Object {
  #options;

  /** @type {Window|null} */
  #popup;

  /** @type {Started|null} */
  #started = null;

  /** @type {PromiseWithResolvers<Progress|null>} */
  #answer = Promise.withResolvers();

  /**
   * Opens the window. Call this directly in the handler of a click, otherwise browsers block it
   *
   * @param {object} options
   * @param {() => Promise<Started>} options.begin asks the server for the address to open
   * @param {(id: string) => Promise<Progress>} options.load
   * @param {(id: string) => Promise<void>} options.cancel
   */
  constructor(options) {
    super();
    this.#options = options;
    this.#popup = window.open("about:blank", "_blank", "popup,width=960,height=820");
    if (this.#popup) {
      // The other page must not reach this one
      this.#popup.opener = null;
    }
  }

  /** @returns {boolean} whether the browser has blocked the window */
  isBlocked() {
    return !this.#popup;
  }

  /**
   * Sends the user to the other site
   *
   * @returns {Promise<void>}
   */
  async start() {
    try {
      this.#started = await this.#options.begin();
    } catch (error) {
      this.#popup?.close();
      throw error;
    }
    if (this.isDisposed()) {
      await this.#options.cancel(this.#started.id);
    } else if (this.#popup) {
      this.#popup.location = this.#started.address;
    }
  }

  /** @returns {Promise<Progress|null>} what has become of it, or null if the user does not want to wait */
  getAnswer() {
    return this.#answer.promise;
  }

  /** @returns {string|undefined} the ID of the request */
  getRequestId() {
    return this.#started?.id;
  }

  /** Opens the same page again, for example because the user has closed it */
  openAgain() {
    if (this.#started) {
      window.open(this.#started.address, "_blank", "noopener");
    }
  }

  /**
   * Asks the server whether there is an answer
   *
   * @returns {Promise<void>}
   */
  async check() {
    if (!this.#started || this.isDisposed()) {
      return;
    }
    let progress;
    try {
      progress = await this.#options.load(this.#started.id);
    } catch (error) {
      if (error.code !== "not_found") {
        throw error;
      }
      progress = { state: "failed", message: error.message };
    }
    if (progress.state !== "waiting" && !this.isDisposed()) {
      this.#popup?.close();
      this.#answer.resolve(progress);
    }
  }

  /** Stops waiting. If the site answers later, nothing happens */
  stop() {
    this.#popup?.close();
    this.#answer.resolve(null);
    if (this.#started) {
      this.#options.cancel(this.#started.id).catch(error => this.warn(error.message));
    }
    this.dispose();
  }
}
