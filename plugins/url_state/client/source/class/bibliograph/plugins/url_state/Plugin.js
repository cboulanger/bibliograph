/* global AbortController */
/**
 * Keeps the address of the page in line with what the user sees, and follows links with such an address.
 *
 * @ignore(AbortController)
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** Browsers limit how often the address may change, so changes are collected for this time, in milliseconds */
  static DELAY = 100;

  /** Entry of `history.state` with the ID of the user whose view the address shows. Links from elsewhere do not have it */
  static USER = "bibliographUser";

  /** Stands for all visitors without an account in that entry */
  static VISITOR = "visitor";

  /** @type {Array<{id: string, part: bibliograph.AddressPart, open: Function}>} */
  #contributions = [];

  /** @type {bibliograph.plugins.url_state.Parts.Description[]|null} null until the server has answered */
  #descriptions = null;

  /** @type {bibliograph.plugins.url_state.Parts|null} */
  #parts = null;

  /** @type {AbortController|null} while a link is being opened */
  #opening = null;

  /** Whether the address of the start was read. Before, nothing may replace it */
  #hasStarted = false;

  /** @type {string|null} what the user saw when a link had failed. The address keeps the link until this changes */
  #afterFailure = null;

  /** @type {number|undefined} */
  #timer;

  /**
   * @returns {Array<{id: string, order: number, part: bibliograph.AddressPart, open: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.address)
  addressParts() {
    const { state, actions } = bibliograph.api;
    const part = new bibliograph.AddressPart();
    this.context.bind(state.library, part, "value");
    const open = async id => {
      if (id && id !== this.context.get(state.library)) {
        await this.context.call(actions.openLibrary, id);
      }
    };
    return [{ id: "library", order: 20, part, open }];
  }

  /** Follows the address, now and when it changes, and then writes it */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  start() {
    const listeners = [];
    const stop = () => listeners.splice(0).forEach(([part, id]) => part.isDisposed() || part.removeListenerById(id));
    this.context.watch(bibliograph.api.points.address, contributions => {
      stop();
      this.#contributions = contributions;
      contributions.forEach(({ part }) => listeners.push([part, part.addListener("changeValue", () => this.#plan())]));
      this.#arrange();
    });
    this.context.onStop(() => {
      stop();
      this.#opening?.abort();
      window.clearTimeout(this.#timer);
    });
    window.addEventListener("hashchange", () => this.#follow(), { signal: this.context.signal });
    // Not awaited, so that the other plugins become ready in the meantime
    this.#begin();
  }

  /**
   * An administrator has changed the settings, or has switched plugins on or off
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.on(bibliograph.plugins.url_state.api.events.changed)
  @bibliograph.annotation.on(bibliograph.api.events.pluginsChanged)
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async describe() {
    const { signal } = this.context;
    try {
      const descriptions = await this.context.request("list_parts", {}, { signal });
      if (!signal.aborted) {
        this.#descriptions = descriptions;
        this.#arrange();
      }
    } catch (error) {
      if (!signal.aborted) {
        throw error;
      }
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async #begin() {
    try {
      await this.describe();
    } catch (error) {
      this.error(`url_state: ${error.message}`);
    }
    if (!this.context.signal.aborted) {
      this.#hasStarted = true;
      await this.#follow();
    }
  }

  /** Brings together what the plugins contribute and what the server says about it */
  #arrange() {
    if (this.#descriptions) {
      this.#parts?.dispose();
      this.#parts = new bibliograph.plugins.url_state.Parts(this.#contributions, this.#descriptions, message => this.error(message));
      this.#plan();
    }
  }

  /**
   * Shows what the address is about
   *
   * @returns {Promise<void>}
   */
  async #follow() {
    if (!this.#parts || !this.#hasStarted) {
      return;
    }
    this.#opening?.abort();
    this.#opening = null;
    this.#afterFailure = null;
    const link = bibliograph.plugins.url_state.Address.parse(window.location.hash);
    const writer = window.history.state?.[Plugin.USER];
    // What another user has left in this tab is no link. What a visitor has seen is one, who has logged in now
    const isOther = ![undefined, Plugin.VISITOR, this.#user()].includes(writer);
    if (isOther || !this.#parts.concerns(link)) {
      this.#plan();
      return;
    }
    const opening = (this.#opening = new AbortController());
    const problems = await this.#parts.open(link, opening.signal);
    if (opening.signal.aborted) {
      return;
    }
    this.#opening = null;
    if (this.context.get(bibliograph.api.state.loginWanted)) {
      return; // The login page tells about the problem
    }
    if (problems.length) {
      this.#afterFailure = this.#describeValues();
      await this.context.dialogs.alert(problems.join("\n"));
    } else {
      this.#plan();
    }
  }

  /** Writes the address soon */
  #plan() {
    window.clearTimeout(this.#timer);
    this.#timer = window.setTimeout(() => this.#write(), Plugin.DELAY);
  }

  /** Writes what the user sees into the address */
  #write() {
    const user = this.#user();
    // After the end of the session, the address stays, so that the user can return to it
    if (!this.#parts || !this.#hasStarted || this.#opening || !user || this.#afterFailure === this.#describeValues()) {
      return;
    }
    this.#afterFailure = null;
    const { hash, pathname, search } = window.location;
    const wanted = bibliograph.plugins.url_state.Address.replace(hash, this.#parts.getIds(), this.#parts.getValues());
    const { state } = window.history;
    if (wanted !== hash || state?.[Plugin.USER] !== user) {
      window.history.replaceState({ ...state, [Plugin.USER]: user }, "", pathname + search + wanted);
    }
  }

  /** @returns {string} the present values, to notice a change */
  #describeValues() {
    return JSON.stringify([...this.#parts.getValues()]);
  }

  /** @returns {string|undefined} ID of the user */
  #user() {
    return this.context.isVisitor ? Plugin.VISITOR : this.context.get(bibliograph.api.state.user)?.id;
  }
}
