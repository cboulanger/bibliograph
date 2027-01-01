/* global qxl */
/**
 * Leads an administrator through the registration of this server at Zotero. The widgets are in `RegistrationWindow.xml`.
 *
 * Object IDs: `open-zotero`, `app-name`, `address`, `callback`, a button to copy each of them, such as `copy-callback`,
 * `client-key`, `client-secret`, `try`, `open-again`, `stop`, `result`, `sign-in`, `problem`, `remove`, `close` and `save`.
 *
 * @typedef {{address: string, client_key: string, has_secret: boolean, sign_in: string, page: string}} Registration
 */
@qx.define.Class()
class RegistrationWindow extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.zotero.markup.RegistrationWindow;

  #options;

  /** @type {Registration} */
  #registration;

  /** @type {bibliograph.plugins.zotero.Visit|null} while the user is at Zotero */
  #visit = null;

  /**
   * @param {object} options
   * @param {Registration} options.registration
   * @param {(values: {address: string, client_key: string, client_secret: string, sign_in: string}) => Promise<Registration>} options.save
   * @param {() => bibliograph.plugins.zotero.Visit} options.tryOut opens Zotero
   * @param {() => Promise<Registration|null>} options.remove returns null if the user does not want this
   */
  constructor(options) {
    super();
    this.#options = options;
    const address = this.getQxObject("address");
    address.addListener("changeValue", () => this.#showAddress());
    for (const id of ["client-key", "client-secret"]) {
      // The browser must not fill in the login data for Bibliograph
      this.getQxObject(id).getContentElement().setAttribute("autocomplete", "new-password");
    }
    this.#show(options.registration);
  }

  /**
   * Stores what was entered. The window stays open, so that it can be tried
   *
   * @override
   * @returns {Promise<void>}
   */
  async submit() {
    if (await this.#run(() => this.#save())) {
      this.getQxObject("result").setValue(this.tr("The registration is stored."));
    }
  }

  /** Closes the window, and does not wait for Zotero any more */
  cancel() {
    this.stopWaiting();
    this.close(null);
  }

  /** Opens the page on which Zotero registers applications */
  openZotero() {
    window.open(this.#registration.page, "_blank", "noopener");
  }

  /** Copies the name of the application */
  copyName() {
    this.#copy("app-name");
  }

  /** Copies the address of this server */
  copyAddress() {
    this.#copy("address");
  }

  /** Copies the address to which Zotero sends users */
  copyCallback() {
    this.#copy("callback");
  }

  /**
   * Stores what was entered, and lets the administrator sign in at Zotero
   *
   * @returns {Promise<void>}
   */
  async tryOut() {
    if (this.#visit) {
      return;
    }
    const visit = this.#options.tryOut(); // Before anything else, so that the browser allows the window
    this.#visit = visit;
    this.#showVisit();
    let answer = null;
    const isStarted = await this.#run(async () => {
      try {
        await this.#save();
        await visit.start();
      } catch (error) {
        visit.stop();
        throw error;
      }
    });
    if (isStarted) {
      answer = await visit.getAnswer();
    }
    if (this.isDisposed() || this.#visit !== visit) {
      return;
    }
    this.#visit = null;
    visit.dispose();
    this.#showVisit();
    if (answer?.state === "done") {
      const { username, user_id: number } = answer;
      const name = `<b>${qx.bom.String.escape(username)}</b>`;
      this.getQxObject("result").setValue(
        username ?
          this.tr("It works. Zotero has answered with the user %1, number %2. Nothing was changed in this account.", name, number) :
          this.tr("It works. Zotero has answered with the user number %1. Nothing was changed in this account.", number)
      );
    } else if (answer) {
      this.#showProblem(answer.message);
    }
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
   * Removes the registration, if the administrator confirms this
   *
   * @returns {Promise<void>}
   */
  async remove() {
    await this.#run(async () => {
      const registration = await this.#options.remove();
      if (registration && !this.isDisposed()) {
        this.#show(registration);
        this.getQxObject("result").setValue("");
      }
    });
  }

  /**
   * @returns {Promise<void>}
   */
  async #save() {
    const text = id => (this.getQxObject(id).getValue() ?? "").trim();
    const registration = await this.#options.save({
      address: text("address"),
      client_key: text("client-key"),
      client_secret: text("client-secret"),
      sign_in: this.getQxObject("sign-in").getSelection()[0].getModel()
    });
    if (!this.isDisposed()) {
      this.#show(registration);
    }
  }

  /**
   * @param {Registration} registration
   */
  #show(registration) {
    this.#registration = registration;
    const { address, client_key: key, has_secret: hasSecret } = registration;
    // The page is at the root of the application, which can be below a path
    const present = new window.URL(".", window.location.href).href.replace(/\/$/, "");
    this.getQxObject("address").setValue(address || present);
    this.getQxObject("client-key").setValue(key);
    this.getQxObject("client-secret").set({ value: "", placeholder: hasSecret ? this.tr("Stored") : "" });
    this.getQxObject("sign-in").setModelSelection([registration.sign_in]);
    this.getQxObject("remove").setVisibility(key || hasSecret ? "visible" : "excluded");
    this.#showAddress();
  }

  /** Shows what follows from the address */
  #showAddress() {
    const address = (this.getQxObject("address").getValue() ?? "").trim().replace(/\/$/, "");
    const host = address.slice(address.indexOf("//") + 2);
    this.getQxObject("app-name").setValue(`Bibliograph (${host})`);
    this.getQxObject("callback").setValue(`${address}/zotero/callback`);
  }

  /** Shows whether the administrator is at Zotero */
  #showVisit() {
    const isWaiting = Boolean(this.#visit);
    this.getQxObject("try").setEnabled(!isWaiting);
    for (const id of ["open-again", "stop"]) {
      this.getQxObject(id).setVisibility(isWaiting ? "visible" : "excluded");
    }
    const text = this.#visit?.isBlocked() ?
      this.tr("Your browser has not opened a window. Click on “Open Zotero again”.") :
      this.tr("Zotero is open in another window. Sign in there.");
    this.getQxObject("result").setValue(isWaiting ? text : "");
  }

  /**
   * @param {string} id of a field
   */
  #copy(id) {
    const field = this.getQxObject(id);
    field.focus();
    field.selectAllText();
    // `navigator.clipboard` exists only with HTTPS
    field.getContentElement().getDomElement().ownerDocument.execCommand("copy");
  }

  /**
   * @param {string} text empty if there is none
   */
  #showProblem(text) {
    this.getQxObject("problem").set({ value: qx.bom.String.escape(String(text)), visibility: String(text) ? "visible" : "excluded" });
  }

  /**
   * Blocks the window while something is running, and shows an error
   *
   * @param {() => Promise<void>} work
   * @returns {Promise<boolean>} whether it was successful, and the window is still open
   */
  async #run(work) {
    this.#showProblem("");
    ["save", "remove"].forEach(id => this.getQxObject(id).setEnabled(false));
    let problem = "";
    try {
      await work();
    } catch (error) {
      problem = error.message;
    }
    if (this.isDisposed()) {
      return false;
    }
    ["save", "remove"].forEach(id => this.getQxObject(id).setEnabled(true));
    this.#showProblem(problem);
    return !problem;
  }
}
