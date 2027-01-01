/* global qxl */
/**
 * Connects libraries in Zotero: the user chooses some of those that the own key reaches, or sets one up by hand. The widgets
 * are in `ConnectWindow.xml`. `edit()` returns the IDs of the libraries that were created, or null.
 *
 * Object IDs: `choose` and `by-hand` for the two ways. For the first one `change-key`, `library-right`, `groups-right`,
 * `notes-right`, `get-key`, `have-key`, `open-again`, `stop`, `create-key`, `key`, `show-libraries`, `state`, `try-again`, `filter`, `select-all`, `mode`, `files`, `present`, and `libraries` with a row for each library, such as
 * `groups-7`, see {@link bibliograph.plugins.zotero.LibraryRow}. For the second one `address`, `name`, `key-source` and
 * `other-key`. For both `problem`, `progress`, `results`, `back`, `cancel` and `connect`.
 *
 * @typedef {{state: "no_key"|"refused"|"unavailable"|"ready", can_request_key: boolean, username: string,
 *   libraries: bibliograph.plugins.zotero.LibraryRow.Choice[], present: Array<{name: string, shared_by: string}>}} Account
 * @typedef {{address: string, name: string, key_source: "owner"|"library", api_key?: string, mode?: string, files?: string}} NewLibrary
 */
@qx.define.Class()
class ConnectWindow extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.zotero.markup.ConnectWindow;

  static KEYS_PAGE = "https://www.zotero.org/settings/keys";

  /** The form for a new key, which these parameters fill in */
  static KEY_FORM = "https://www.zotero.org/settings/keys/new?name=Bibliograph&library_access=1&notes_access=1&write_access=1&all_groups=write";

  #options;

  /** @type {Account|null} null while it is loaded */
  #account = null;

  /** @type {bibliograph.plugins.zotero.LibraryRow[]} */
  #rows = [];

  /** @type {string[]} IDs of the libraries that were created */
  #created = [];

  #isBusy = false;

  /** @type {"request"|"waiting"|"enter"|null} how the user gets a key at the moment */
  #keyStep = null;

  /** @type {bibliograph.plugins.zotero.Visit|null} while the user is at Zotero */
  #visit = null;

  /**
   * @param {object} options
   * @param {() => Promise<Account>} options.loadAccount
   * @param {(key: string) => Promise<Account>} options.changeKey
   * @param {(rights: {library: string, groups: string, notes: boolean}) => bibliograph.plugins.zotero.Visit}
   *   options.visitZotero opens Zotero, which then creates a key
   * @param {(visit: bibliograph.plugins.zotero.Visit, answer: bibliograph.plugins.zotero.Visit.Progress) => Promise<boolean>}
   *   options.useKey returns whether the new key is stored, possibly after a question
   * @param {(library: NewLibrary) => Promise<string>} options.connect returns the ID
   */
  constructor(options) {
    super();
    this.#options = options;
    const group = new qx.ui.form.RadioGroup();
    const choose = this.#addWay("choose", "chooseHeading", this.tr("Choose libraries from Zotero"), this.tr("All libraries that your key gives access to, and that you do not have here yet"));
    const byHand = this.#addWay("by-hand", "handHeading", this.tr("Set up a library by hand"), this.tr("For a public library, or one that needs another key"));
    group.add(choose, byHand);
    group.addListener("changeSelection", () => this.#showWay());
    const link = `<a href="${ConnectWindow.KEYS_PAGE}" target="_blank" rel="noopener noreferrer" style="color: inherit">zotero.org/settings/keys</a>`;
    this.getQxObject("keyHelp").setValue(
      this.tr("Your keys are on %1. The key is stored encrypted in “API keys”, in the menu with your name. Nobody else sees it.", link)
    );
    for (const id of ["key", "other-key"]) {
      // The browser must not fill in the password for Bibliograph
      this.getQxObject(id).getContentElement().setAttribute("autocomplete", "new-password");
    }
    this.getQxObject("filter").set({ liveUpdate: true });
    this.getQxObject("filter").addListener("changeValue", () => this.#filter());
    this.getQxObject("mode").addListener("changeSelection", () => this.getQxObject("files").setEnabled(this.#valueOf("mode") === "copy"));
    this.getQxObject("key-source").addListener("changeSelection", () => {
      this.getQxObject("other-key").setVisibility(this.#valueOf("key-source") === "other" ? "visible" : "excluded");
    });
    this.#showAccount();
  }

  /**
   * Connects what the user has chosen or entered. Enter in a field for a key uses the key instead
   *
   * @override
   * @returns {Promise<void>}
   */
  async submit() {
    if (this.#isBusy) {
      return;
    }
    if (this.#isChoosing() && this.#keyStep) {
      if (this.#keyStep === "enter") {
        await this.saveKey();
      }
      return;
    }
    if (this.getQxObject("connect").isEnabled() && this.getQxObject("ways").isVisible()) {
      await this.#connect(this.#isChoosing() ? this.#chosen() : [this.#entered()]);
    }
  }

  /** Closes the window. Libraries that were created stay */
  cancel() {
    this.#visit?.stop();
    this.#visit = null;
    this.close(this.#created.length ? this.#created : null);
  }

  /**
   * Asks Zotero what the key of the user reaches
   *
   * @returns {Promise<void>}
   */
  async load() {
    this.#account = null;
    this.#showAccount();
    await this.#run(async () => {
      this.#account = await this.#options.loadAccount();
    });
    if (!this.isDisposed()) {
      this.#account ??= { state: "unavailable", username: "", libraries: [], present: [] };
      this.#showAccount();
    }
  }

  /** Lets the user get another key */
  askForKey() {
    this.#showKeyStep(this.#account?.can_request_key ? "request" : "enter");
    if (this.#keyStep === "enter") {
      this.getQxObject("key").focus();
    }
  }

  /** Lets the user enter a key that exists already */
  enterKey() {
    this.#showKeyStep("enter");
    this.getQxObject("key").focus();
  }

  /** Opens the page on which the user creates a key to copy */
  openKeyForm() {
    window.open(ConnectWindow.KEY_FORM, "_blank", "noopener");
    this.getQxObject("key").focus();
  }

  /**
   * Opens Zotero, waits until the new key is here, and shows its libraries
   *
   * @returns {Promise<void>}
   */
  async getKey() {
    if (this.#visit || this.#isBusy) {
      return;
    }
    const visit = this.#options.visitZotero({
      library: this.#valueOf("library-right"),
      groups: this.#valueOf("groups-right"),
      notes: this.getQxObject("notes-right").getValue()
    });
    this.#visit = visit;
    this.#showKeyStep("waiting");
    let answer = null;
    if (await this.#run(() => visit.start())) {
      answer = await visit.getAnswer();
    }
    if (this.isDisposed() || this.#visit !== visit) {
      return; // The user does not want to wait
    }
    let isStored = false;
    const isAnswered = answer && (await this.#run(async () => {
      if (answer.state === "failed") {
        throw new Error(answer.message);
      }
      isStored = await this.#options.useKey(visit, answer);
    }));
    if (this.isDisposed()) {
      return;
    }
    this.#visit = null;
    visit.dispose();
    if (isAnswered && isStored) {
      await this.load();
    } else {
      this.#showKeyStep("request");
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
    this.#showKeyStep("request");
  }

  /**
   * Stores the key that was entered, and shows its libraries
   *
   * @returns {Promise<void>}
   */
  async saveKey() {
    const field = this.getQxObject("key");
    const key = (field.getValue() ?? "").trim();
    if (!key) {
      field.focus();
      return;
    }
    const isStored = await this.#run(async () => {
      this.#account = await this.#options.changeKey(key);
    });
    if (isStored) {
      field.setValue("");
      this.#showAccount();
    }
  }

  /** Ticks all libraries that are shown, or none if all of them are ticked */
  selectAll() {
    const shown = this.#rows.filter(row => row.isVisible());
    const isSelected = shown.some(row => !row.isSelected());
    shown.forEach(row => row.select(isSelected));
  }

  /**
   * Shows the list again after some libraries could not be connected
   *
   * @returns {Promise<void>}
   */
  async goBack() {
    const wanted = new Map(this.#chosen().map(({ address, name }) => [address, name]));
    this.getQxObject("results").exclude();
    this.getQxObject("ways").show();
    await this.load();
    if (!this.isDisposed()) {
      this.#rows.forEach(row => {
        const name = wanted.get(row.getAddress());
        if (name !== undefined) {
          row.getQxObject("name").setValue(name);
          row.select(true);
        }
      });
    }
  }

  // Connecting

  /** @returns {NewLibrary[]} the libraries that are ticked, also those that the filter hides */
  #chosen() {
    const [mode, files] = ["mode", "files"].map(id => this.#valueOf(id));
    return this.#rows
      .filter(row => row.isSelected())
      .map(row => ({ address: row.getAddress(), name: row.getLibraryName(), key_source: "owner", mode, files }));
  }

  /** @returns {NewLibrary} */
  #entered() {
    const text = id => (this.getQxObject(id).getValue() ?? "").trim();
    const key = this.#valueOf("key-source");
    return {
      address: text("address"),
      name: text("name"),
      key_source: key === "own" ? "owner" : "library",
      api_key: key === "other" ? text("other-key") : ""
    };
  }

  /**
   * @param {NewLibrary[]} libraries
   * @returns {Promise<void>}
   */
  async #connect(libraries) {
    if (libraries.some(({ address, name }) => !address || !name)) {
      this.#showProblem(this.tr("Please enter the library in Zotero and a name."));
      return;
    }
    const results = [];
    await this.#run(async () => {
      for (const [index, library] of libraries.entries()) {
        if (this.isDisposed()) {
          return; // The user has closed the window
        }
        if (libraries.length > 1) {
          this.getQxObject("progress").setValue(this.tr("Connecting library %1 of %2 …", index + 1, libraries.length));
        }
        try {
          this.#created.push(await this.#options.connect(library));
          results.push({ name: library.name, problem: "" });
        } catch (error) {
          results.push({ name: library.name, problem: error.message });
        }
      }
    });
    if (this.isDisposed()) {
      return;
    }
    const failed = results.filter(({ problem }) => problem);
    if (!failed.length) {
      this.cancel();
    } else if (results.length === 1) {
      this.#showProblem(failed[0].problem);
    } else {
      this.#showResults(results);
    }
  }

  /**
   * @param {Array<{name: string, problem: string}>} results
   */
  #showResults(results) {
    const container = this.getQxObject("results");
    container.removeAll().forEach(widget => widget.destroy());
    const number = results.filter(({ problem }) => !problem).length;
    const heading = new qx.ui.basic.Label(this.tr("%1 of %2 libraries are connected", number, results.length));
    container.add(heading.set({ font: "bold", paddingBottom: 8 }));
    results.forEach(({ name, problem }) => {
      const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(8)).set({ decorator: "border-top", padding: [8, 0] });
      const icon = problem ? "@BootstrapIcons/exclamation-triangle/16" : "@BootstrapIcons/check-lg/16";
      line.add(new qx.ui.basic.Image(icon).set({ textColor: problem ? "invalid" : null, alignY: "top" }));
      line.add(new qx.ui.basic.Label(qx.bom.String.escape(name)).set({ rich: true, wrap: true, width: 230 }));
      const text = problem ? this.tr("%1. Nothing was created.", problem.replace(/\.$/, "")) : this.tr("Its items are being fetched");
      const label = new qx.ui.basic.Label(qx.bom.String.escape(String(text)));
      line.add(label.set({ rich: true, wrap: true, textColor: "text-muted" }), { flex: 1 });
      container.add(line);
    });
    this.getQxObject("ways").exclude();
    container.show();
    this.#showButtons();
  }

  // What the window shows

  /**
   * @param {string} id
   * @param {string} place ID of the container
   * @param {string} label
   * @param {string} description
   * @returns {qx.ui.form.RadioButton}
   */
  #addWay(id, place, label, description) {
    const button = new qx.ui.form.RadioButton(label).set({ font: "bold" });
    this.getQxObject(place).add(button);
    this.getQxObject(place).add(new qx.ui.basic.Label(description).set({ rich: true, wrap: true, textColor: "text-muted", paddingLeft: 22 }));
    this.addOwnedQxObject(button, id);
    return button;
  }

  /** @returns {boolean} whether the user chooses from the list, and does not enter an address */
  #isChoosing() {
    return this.getQxObject("choose").getValue();
  }

  /**
   * @param {string} id of a box with options
   * @returns {string|undefined}
   */
  #valueOf(id) {
    return this.getQxObject(id).getSelection()[0]?.getModel();
  }

  /** Shows the part that belongs to the way */
  #showWay() {
    const isChoosing = this.#isChoosing();
    this.getQxObject("choosePart").setVisibility(isChoosing ? "visible" : "excluded");
    this.getQxObject("handPart").setVisibility(isChoosing ? "excluded" : "visible");
    this.#showProblem("");
    this.#showButtons();
  }

  /** Shows what the key reaches, or why this is not known */
  #showAccount() {
    const account = this.#account;
    const { state, username = "", libraries = [], present = [] } = account ?? {};
    const show = (id, isVisible) => this.getQxObject(id).setVisibility(isVisible ? "visible" : "excluded");
    const texts = {
      refused: this.tr("Zotero does not accept your key any more. Create a new one, and enter it with “Change key …”. All libraries that use it follow."),
      unavailable: this.tr("Zotero does not answer at the moment."),
      ready: libraries.length ? "" : this.tr("You have all libraries here that your key gives access to.")
    };
    const text = account ? texts[state] ?? "" : this.tr("Asking Zotero …");
    show("keyLine", account && state !== "no_key");
    this.getQxObject("username").setValue(username ? this.tr("Your key (%1)", username) : this.tr("Your key"));
    show("filter", libraries.length);
    show("select-all", libraries.length);
    this.#showKeyStep(state === "no_key" ? (account.can_request_key ? "request" : "enter") : null);
    show("stateLine", String(text));
    this.getQxObject("state").setValue(text);
    show("try-again", state === "unavailable");
    show("listPart", libraries.length);
    this.#showRows(libraries);
    show("present", present.length);
    const names = present
      .map(each => (each.shared_by ? this.tr("%1 (shared by %2)", each.name, each.shared_by) : each.name))
      .map(name => qx.bom.String.escape(String(name)));
    this.getQxObject("present").setValue(
      this.trn("You have one more library of this key already: %1.", "You have %2 more libraries of this key already: %1.", names.length, names.join(", "), names.length)
    );
    this.#showKeys(state, username);
    this.#showButtons();
  }

  /**
   * Shows how the user gets a key
   *
   * @param {"request"|"waiting"|"enter"|null} step
   */
  #showKeyStep(step) {
    this.#keyStep = step;
    const parts = { requestPart: "request", waitPart: "waiting", keyPart: "enter" };
    for (const [id, each] of Object.entries(parts)) {
      this.getQxObject(id).setVisibility(each === step ? "visible" : "excluded");
    }
    this.getQxObject("steps").setVisibility(this.#account?.can_request_key ? "excluded" : "visible");
    this.getQxObject("waiting").setValue(
      this.#visit?.isBlocked() ?
        this.tr("Your browser has not opened a window. Click on “Open Zotero again”.") :
        this.tr("Zotero is open in another window. Sign in there if it asks you, check the rights, and save the key. The list of your libraries then appears here.")
    );
    this.#showButtons();
  }

  /**
   * @param {bibliograph.plugins.zotero.LibraryRow.Choice[]} libraries
   */
  #showRows(libraries) {
    const container = this.getQxObject("libraries");
    this.#rows.forEach(row => {
      container.removeOwnedQxObject(row);
      row.destroy();
    });
    this.#rows = libraries.map(library => {
      const row = new bibliograph.plugins.zotero.LibraryRow(library);
      row.addListener("change", () => this.#showButtons());
      container.add(row);
      container.addOwnedQxObject(row, library.address.replace("/", "-"));
      return row;
    });
    this.#filter();
  }

  /**
   * Offers the keys that are possible for a library that is set up by hand
   *
   * @param {string|undefined} state
   * @param {string} username
   */
  #showKeys(state, username) {
    const box = this.getQxObject("key-source");
    const before = this.#valueOf("key-source");
    box.removeAll().forEach(item => item.destroy());
    const options = {
      ...(state === "ready" ? { own: this.tr("My key (%1)", username) } : {}),
      none: this.tr("No key: the library is public, and can only be read"),
      other: this.tr("Another key")
    };
    Object.entries(options).forEach(([value, label]) => box.add(new qx.ui.form.ListItem(label, null, value)));
    if (before in options && before !== "none") {
      box.setModelSelection([before]);
    }
  }

  /** Shows the rows that contain the text in the filter */
  #filter() {
    const text = (this.getQxObject("filter").getValue() ?? "").trim().toLowerCase();
    this.#rows.forEach(row => row.filter(text));
  }

  /** Shows which buttons can be used */
  #showButtons() {
    const isChoosing = this.#isChoosing();
    const hasResults = this.getQxObject("results").isVisible();
    const number = this.#rows.filter(row => row.isSelected()).length;
    this.getQxObject("connect").set({
      label: isChoosing && number ? this.trn("Connect 1 library", "Connect %1 libraries", number, number) : this.tr("Connect"),
      enabled: !this.#isBusy && (!isChoosing || number > 0),
      visibility: hasResults ? "excluded" : "visible"
    });
    this.getQxObject("back").setVisibility(hasResults ? "visible" : "excluded");
    this.getQxObject("cancel").setLabel(hasResults ? this.tr("Close") : this.tr("Cancel"));
    this.getQxObject("ways").setEnabled(!this.#isBusy);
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
    this.#isBusy = true;
    this.#showProblem("");
    this.#showButtons();
    let problem = "";
    try {
      await work();
    } catch (error) {
      problem = error.message;
    }
    this.#isBusy = false;
    if (this.isDisposed()) {
      return false;
    }
    this.getQxObject("progress").setValue("");
    this.#showProblem(problem);
    this.#showButtons();
    return !problem;
  }
}
