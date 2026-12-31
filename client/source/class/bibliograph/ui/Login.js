/**
 * The login form. Object IDs: `notice` for the message of the administrators, `username`, `password`, `submit`, and `message`
 * for the reason why a login has failed. `guest` is the button for visitors without an account, below `guestNotice`. Both are
 * there only if a plugin lets them in. `leave` leads to the public libraries, if there are any.
 */
@qx.define.Class({ events: { login: "qx.event.type.Data", leave: "qx.event.type.Event" } })
class Login extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.VBox(10));
    this.set({ width: 300 });
    this.add(new qx.ui.basic.Label("Bibliograph").set({ font: "headline" }));
    this.add(this.getQxObject("notice"));
    this.add(this.getQxObject("guestNotice"));
    this.add(this.getQxObject("guest"));
    this.add(new qx.ui.basic.Label(this.tr("User name")).set({ buddy: this.getQxObject("username") }));
    this.add(this.getQxObject("username"));
    this.add(new qx.ui.basic.Label(this.tr("Password")).set({ buddy: this.getQxObject("password") }));
    this.add(this.getQxObject("password"));
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("submit"));
    this.add(this.getQxObject("leave"));
    this.addListener("keypress", event => {
      // These buttons handle the key themselves
      const isButton = ["guest", "leave"].some(id => event.getTarget() === this.getQxObject(id));
      if (event.getKeyIdentifier() === "Enter" && !isButton) {
        this.getQxObject("submit").execute();
      }
    });
    this.addListener("appear", () => this.getQxObject("username").focus());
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
    this.getQxObject("submit").setEnabled(true);
    this.getQxObject("guest").setEnabled(true);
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
      this.fireDataEvent("login", { username, password });
    });
    return button;
  }
}
