/* global qxl */
/**
 * What a user has to do with Zotero: the account there for signing in, and the key for libraries. The widgets are in
 * `AccountWindow.xml`. `edit()` returns "key" if the user wants to get a key, otherwise null.
 *
 * Object IDs: `connected`, `connect`, `open-again`, `stop` and `disconnect` for signing in, `key`, `get-key` and `remove-key`
 * for the key, `problem` and `close`.
 *
 * @typedef {{sign_in: "possible"|"closed"|"refused", connected: {username: string, user_id: string, since: number}|null, has_password: boolean,
 *   may_create: boolean, has_key: boolean, key_libraries: string[]}} ZoteroAccount
 */
@qx.define.Class()
class AccountWindow extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.zotero.markup.AccountWindow;

  #options;

  /** @type {ZoteroAccount} */
  #account;

  /** @type {bibliograph.plugins.zotero.Visit|null} while the user is at Zotero */
  #visit = null;

  /**
   * @param {object} options
   * @param {ZoteroAccount} options.account
   * @param {() => Promise<ZoteroAccount>} options.load
   * @param {() => bibliograph.plugins.zotero.Visit} options.connect opens Zotero
   * @param {(account: ZoteroAccount) => Promise<void>} options.disconnect may ask the user first
   * @param {() => Promise<void>} options.removeKey the same
   */
  constructor(options) {
    super();
    this.#options = options;
    this.#show(options.account);
  }

  /** Closes the window, and does not wait for Zotero any more */
  cancel() {
    this.stopWaiting();
    this.close(null);
  }

  /** Lets the user get a key in the window for new libraries */
  getKey() {
    this.stopWaiting();
    this.close("key");
  }

  /**
   * Lets the user sign in with Zotero from now on
   *
   * @returns {Promise<void>}
   */
  async connectAccount() {
    if (this.#visit) {
      return;
    }
    const visit = this.#options.connect();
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
    await this.#run(async () => {
      if (problem) {
        throw new Error(problem);
      }
    });
  }

  /** Opens the page of Zotero again */
  openAgain() {
    this.#visit?.openAgain();
  }

  /** Does not wait for Zotero any more */
  stopWaiting() {
    const visit = this.#visit;
    this.#visit = null;
    visit?.stop();
    this.#showVisit();
  }

  /**
   * @returns {Promise<void>}
   */
  async disconnectAccount() {
    await this.#run(() => this.#options.disconnect(this.#account));
  }

  /**
   * @returns {Promise<void>}
   */
  async removeKey() {
    await this.#run(() => this.#options.removeKey());
  }

  /**
   * Does something and shows the result, or an error
   *
   * @param {() => Promise<void>} work
   * @returns {Promise<void>}
   */
  async #run(work) {
    let problem = "";
    try {
      await work();
      const account = await this.#options.load();
      if (!this.isDisposed()) {
        this.#show(account);
      }
    } catch (error) {
      problem = error.message;
    }
    if (!this.isDisposed()) {
      this.getQxObject("problem").set({ value: qx.bom.String.escape(problem), visibility: problem ? "visible" : "excluded" });
    }
  }

  /**
   * @param {ZoteroAccount} account
   */
  #show(account) {
    this.#account = account;
    const { sign_in: signIn, connected, may_create: mayCreate, has_key: hasKey, key_libraries: libraries } = account;
    const { escape } = qx.bom.String;
    const show = (id, isVisible) => this.getQxObject(id).setVisibility(isVisible ? "visible" : "excluded");
    show("signInPart", signIn === "possible" || connected);
    show("connect", !connected);
    show("disconnect", connected);
    let text = this.tr("Connect your account at Zotero, and you can sign in to Bibliograph without a password. Bibliograph stores your number and user name there, and gets no access to your libraries by this.");
    if (connected) {
      const language = qx.locale.Manager.getInstance().getLanguage();
      const date = new Date(connected.since * 1000).toLocaleDateString(language, { dateStyle: "long" });
      text = this.tr("You can sign in with your account <b>%1</b> at Zotero, connected on %2.", escape(connected.username || connected.user_id), date);
      if (signIn !== "possible") {
        text = `${text} ${this.tr("At the moment, this is not possible here.")}`;
      }
    }
    this.getQxObject("connected").setValue(text);

    show("keyPart", mayCreate || hasKey);
    show("get-key", mayCreate);
    show("remove-key", hasKey);
    this.getQxObject("get-key").setLabel(hasKey ? this.tr("Get a new key …") : this.tr("Get a key …"));
    const names = escape(libraries.join(", "));
    const used = libraries.length ? this.tr("A key is stored. These libraries use it: %1.", names) : this.tr("A key is stored. No library uses it.");
    this.getQxObject("key").setValue(hasKey ? used : this.tr("No key is stored. You need one to connect your libraries in Zotero."));
  }

  /** Shows whether the user is at Zotero */
  #showVisit() {
    const isWaiting = Boolean(this.#visit);
    this.getQxObject("connect").setEnabled(!isWaiting);
    for (const id of ["open-again", "stop"]) {
      this.getQxObject(id).setVisibility(isWaiting ? "visible" : "excluded");
    }
  }
}
