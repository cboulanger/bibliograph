/**
 * Receives events of the server. The browser connects again by itself after an interruption.
 *
 * @ignore(EventSource.*)
 */
@qx.decorator.Class({ name: "bibliograph.io.EventStream" })
class EventStream {
  /** Milliseconds to wait after the server has refused the connection */
  static RETRY_AFTER = 5000;

  /** @type {EventSource} */
  #source;

  /** @type {number|undefined} */
  #timer;

  /**
   * @param {string} url
   * @param {(type: string, data: Record<string, unknown>) => void} onEvent
   * @param {() => void} onRefused called some time after the server has refused the connection, for example because the
   *   session has ended. The stream is closed then
   */
  constructor(url, onEvent, onRefused) {
    this.#source = new EventSource(url);
    this.#source.addEventListener("message", message => {
      const { type, data } = JSON.parse(message.data);
      onEvent(type, data);
    });
    this.#source.addEventListener("error", () => {
      if (this.#source.readyState === EventSource.CLOSED) {
        this.#timer = setTimeout(onRefused, EventStream.RETRY_AFTER);
      }
    });
  }

  /** Ends the connection */
  close() {
    clearTimeout(this.#timer);
    this.#source.close();
  }
}
