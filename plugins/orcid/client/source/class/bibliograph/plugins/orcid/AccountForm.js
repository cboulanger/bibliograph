/* global qxl */
/**
 * The ORCID iD of the user, in the window with the settings. The widgets are in `AccountForm.xml`.
 *
 * Object IDs: `text`, `address`, `connect`, `open-again`, `stop`, `disconnect` and `problem`.
 *
 * @asset(bibliograph/plugins/orcid/orcid.svg)
 *
 * @typedef {{can_connect: boolean, connected: {address: string, name: string, since: number}|null}} OrcidAccount
 */
@qx.define.Class()
class AccountForm extends qxl.markup.Form {
  static markup = bibliograph.plugins.orcid.markup.AccountForm;

  #options;

  /** @type {bibliograph.Visit|null} while the user is at ORCID */
  #visit = null;

  /**
   * @param {object} options
   * @param {() => Promise<OrcidAccount>} options.load
   * @param {() => bibliograph.Visit} options.connect opens ORCID
   * @param {() => Promise<void>} options.disconnect may ask the user first
   */
  constructor(options) {
    super();
    this.#options = options;
    // The file is larger, and ORCID recommends this size
    this.getQxObject("connect").getChildControl("icon").set({ scale: true, width: 16, height: 16 });
  }

  /**
   * Shows the present state
   *
   * @returns {Promise<void>}
   */
  async load() {
    const account = await this.#options.load();
    if (!this.isDisposed()) {
      this.#show(account);
    }
  }

  /**
   * Lets the user sign in at ORCID
   *
   * @returns {Promise<void>}
   */
  async connectAccount() {
    if (this.#visit) {
      return;
    }
    const visit = this.#options.connect(); // Before anything else, so that the browser allows the window
    this.#visit = visit;
    this.#showVisit();
    let problem = "";
    try {
      await visit.start();
      const answer = await visit.getAnswer();
      problem = answer?.message ?? "";
    } catch (error) {
      visit.stop();
      problem = error.message;
    }
    if (this.isDisposed() || this.#visit !== visit) {
      return;
    }
    this.#visit = null;
    visit.dispose();
    this.#showVisit();
    await this.#run(() => {
      if (problem) {
        throw new Error(problem);
      }
    });
  }

  /** Opens the page of ORCID again */
  openAgain() {
    this.#visit?.openAgain();
  }

  /** Does not wait for ORCID any more */
  stopWaiting() {
    const visit = this.#visit;
    this.#visit = null;
    visit?.stop();
    if (!this.isDisposed()) {
      this.#showVisit();
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async disconnectAccount() {
    await this.#run(() => this.#options.disconnect());
  }

  /**
   * Does something and shows the result, or an error
   *
   * @param {() => Promise<void>|void} work
   * @returns {Promise<void>}
   */
  async #run(work) {
    let problem = "";
    try {
      await work();
      await this.load();
    } catch (error) {
      problem = error.message;
    }
    if (!this.isDisposed()) {
      this.getQxObject("problem").set({ value: qx.bom.String.escape(problem), visibility: problem ? "visible" : "excluded" });
    }
  }

  /**
   * @param {OrcidAccount} account
   */
  #show({ can_connect: canConnect, connected }) {
    const { escape } = qx.bom.String;
    const show = (id, isVisible) => this.getQxObject(id).setVisibility(isVisible ? "visible" : "excluded");
    this.getWidget().setVisibility(canConnect || connected ? "visible" : "excluded");
    show("connect", !connected);
    show("disconnect", connected);
    show("entry", connected);
    let text = this.tr("Sign in at ORCID, and Bibliograph knows which author you are. It stores your ORCID iD and your name there, and gets no access to your account. You still log in to Bibliograph as before.");
    if (connected) {
      const language = qx.locale.Manager.getInstance().getLanguage();
      const date = new Date(connected.since * 1000).toLocaleDateString(language, { dateStyle: "long" });
      text =
        connected.name ?
          this.tr("Your account is connected with this ORCID iD of <b>%1</b>, since %2. Only administrators, and managers of libraries whose items you have created or changed, can find this with queries.", escape(connected.name), date) :
          this.tr("Your account is connected with this ORCID iD, since %1. Only administrators, and managers of libraries whose items you have created or changed, can find this with queries.", date);
      const address = escape(connected.address);
      this.getQxObject("address").setValue(`<a href="${address}" target="_blank" rel="noopener">${address}</a>`);
    }
    this.getQxObject("text").setValue(text);
  }

  /** Shows whether the user is at ORCID */
  #showVisit() {
    const isWaiting = Boolean(this.#visit);
    this.getQxObject("connect").setEnabled(!isWaiting);
    for (const id of ["open-again", "stop"]) {
      this.getQxObject(id).setVisibility(isWaiting ? "visible" : "excluded");
    }
  }
}
