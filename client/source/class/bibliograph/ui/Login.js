/**
 * The login form. Object IDs: `notice` for the message of the administrators, `username`, `password`, `submit`, and `message`
 * for the reason why a login has failed. `guest` is the button for visitors without an account, below `guestNotice`. Both are
 * there only if a plugin lets them in. `ways` has a button for each other site at which users can log in, with the ID of the
 * plugin. After a login there with an account that nobody has connected yet, `arrival` says so, `submit` connects it, and
 * `back` leads to the normal form. `leave` leads to the public libraries, if there are any.
 */
@qx.define.Class({ events: { login: "qx.event.type.Data", forgetArrival: "qx.event.type.Event", leave: "qx.event.type.Event" } })
class Login extends qx.ui.container.Composite {
  /** Whether the user enters the password to connect an account at another site */
  #isConnecting = false;

  constructor() {
    super(new qx.ui.layout.VBox(10));
    this.set({ width: 300 });
    this.add(new qx.ui.basic.Label("Bibliograph").set({ font: "headline" }));
    this.add(this.getQxObject("notice"));
    this.add(this.getQxObject("guestNotice"));
    this.add(this.getQxObject("guest"));
    this.add(this.getQxObject("arrival"));
    this.add(new qx.ui.basic.Label(this.tr("User name")).set({ buddy: this.getQxObject("username") }));
    this.add(this.getQxObject("username"));
    this.add(new qx.ui.basic.Label(this.tr("Password")).set({ buddy: this.getQxObject("password") }));
    this.add(this.getQxObject("password"));
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("submit"));
    this.add(this.getQxObject("ways"));
    this.add(this.getQxObject("back"));
    this.add(this.getQxObject("leave"));
    this.addListener("keypress", event => {
      // These buttons handle the key themselves
      const isButton = event.getTarget() instanceof qx.ui.form.Button;
      if (event.getKeyIdentifier() === "Enter" && !isButton) {
        this.getQxObject("submit").execute();
      }
    });
    this.addListener("appear", () => this.getQxObject("username").focus());
    // With the button "Back" of the browser, the page returns as the user has left it to log in at another site
    window.addEventListener("pageshow", event => event.persisted && this.#enable());
  }

  /**
   * Shows what administrators want to tell everybody.
   *
   * @param {string} text plain text, or an empty string
   */
  showNotice(text) {
    this.getQxObject("notice").set({ value: bibliograph.api.toHtml(text), visibility: text ? "visible" : "excluded" });
  }

  /**
   * Shows or hides the button for visitors without an account.
   *
   * @param {Record<string, string>|null} notice what they should know, as plain text by language. Null hides the button
   */
  showGuestLogin(notice) {
    this.getQxObject("guestNotice").set({
      value: bibliograph.api.toHtml(bibliograph.api.localize(notice ?? {})),
      visibility: notice ? "visible" : "excluded"
    });
    this.getQxObject("guest").setVisibility(notice ? "visible" : "excluded");
  }

  /**
   * Shows other sites at which users can log in, or what has become of a login there.
   *
   * @param {Array<{id: string, name: string}>} ways
   * @param {{site: string, username: string, problem: string}|null} arrival
   */
  showWays(ways, arrival) {
    const container = this.getQxObject("ways");
    container.removeAll().forEach(widget => {
      container.removeOwnedQxObject(widget);
      widget.destroy();
    });
    this.#isConnecting = Boolean(arrival && !arrival.problem);
    if (ways.length && !this.#isConnecting) {
      const separator = new qx.ui.basic.Label(this.tr("or")).set({ textColor: "text-muted", alignX: "center" });
      container.add(separator);
      container.addOwnedQxObject(separator, "separator");
      ways.forEach(({ id, name }) => {
        const button = new qx.ui.form.Button(this.tr("Sign in with %1", name));
        button.addListener("execute", () => {
          container.setEnabled(false);
          this.fireDataEvent("login", { external: id });
        });
        container.add(button);
        container.addOwnedQxObject(button, id);
      });
    }
    container.setVisibility(ways.length && !this.#isConnecting ? "visible" : "excluded");
    const { escape } = qx.bom.String;
    this.getQxObject("arrival").set({
      value: this.#isConnecting ?
        this.tr(
          "%1 says that you are <b>%2</b>. This account is not connected with one here yet.<br><br><b>I have an account here</b><br>Log in once with your password. From then on, %1 is enough.",
          escape(arrival.site),
          escape(arrival.username)
        ) :
        "",
      visibility: this.#isConnecting ? "visible" : "excluded"
    });
    this.getQxObject("submit").setLabel(this.#isConnecting ? this.tr("Log in and connect") : this.tr("Log in"));
    this.getQxObject("back").setVisibility(this.#isConnecting ? "visible" : "excluded");
    if (arrival) {
      this.showMessage(escape(arrival.problem));
    }
  }

  /**
   * @param {boolean} isOffered whether there are public libraries
   */
  offerWayBack(isOffered) {
    this.getQxObject("leave").setVisibility(isOffered ? "visible" : "excluded");
  }

  /**
   * Shows a message, for example why the login has failed, and lets the user try again.
   *
   * @param {string} text
   */
  showMessage(text) {
    this.getQxObject("message").set({ value: text, visibility: text ? "visible" : "excluded" });
    this.getQxObject("password").resetValue();
    this.#enable();
  }

  /** Lets the user try again */
  #enable() {
    ["submit", "guest", "ways"].forEach(id => this.getQxObject(id).setEnabled(true));
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  arrival() {
    return new qx.ui.basic.Label().set({ rich: true, visibility: "excluded" });
  }

  /** @returns {qx.ui.container.Composite} */
  @qx.define.Object()
  ways() {
    return new qx.ui.container.Composite(new qx.ui.layout.VBox(10)).set({ visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  back() {
    const button = new qx.ui.form.Button(this.tr("Back")).set({ visibility: "excluded" });
    button.addListener("execute", () => this.fireEvent("forgetArrival"));
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  notice() {
    return new qx.ui.basic.Label().set({ rich: true, selectable: true, visibility: "excluded" });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  guestNotice() {
    return new qx.ui.basic.Label().set({ rich: true, visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  guest() {
    const button = new qx.ui.form.Button(this.tr("Try it without an account")).set({ marginBottom: 15, visibility: "excluded" });
    button.addListener("execute", () => {
      button.setEnabled(false);
      this.fireDataEvent("login", { guest: true });
    });
    return button;
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.define.Object()
  username() {
    return new qx.ui.form.TextField();
  }

  /** @returns {qx.ui.form.PasswordField} */
  @qx.define.Object()
  password() {
    return new qx.ui.form.PasswordField();
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, textColor: "invalid", visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  leave() {
    const button = new qx.ui.form.Button(this.tr("To the public libraries")).set({ visibility: "excluded" });
    button.addListener("execute", () => this.fireEvent("leave"));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  submit() {
    const button = new qx.ui.form.Button(this.tr("Log in")).set({ appearance: "primary-button" });
    button.addListener("execute", () => {
      button.setEnabled(false);
      const [username, password] = ["username", "password"].map(id => this.getQxObject(id).getValue() ?? "");
      this.fireDataEvent("login", { username, password, connect: this.#isConnecting });
    });
    return button;
  }
}
