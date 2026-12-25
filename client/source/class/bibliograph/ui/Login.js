/**
 * The login form.
 */
@qx.decorator.Class({ name: "bibliograph.ui.Login", events: { login: "qx.event.type.Data" } })
class Login extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.VBox(10));
    this.set({ width: 300 });
    this.add(new qx.ui.basic.Label("Bibliograph").set({ font: "headline" }));
    this.add(new qx.ui.basic.Label(this.tr("User name")).set({ buddy: this.getQxObject("username") }));
    this.add(this.getQxObject("username"));
    this.add(new qx.ui.basic.Label(this.tr("Password")).set({ buddy: this.getQxObject("password") }));
    this.add(this.getQxObject("password"));
    this.add(this.getQxObject("message"));
    this.add(this.getQxObject("submit"));
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Enter") {
        this.getQxObject("submit").execute();
      }
    });
    this.addListener("appear", () => this.getQxObject("username").focus());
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
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  username() {
    return new qx.ui.form.TextField();
  }

  /** @returns {qx.ui.form.PasswordField} */
  @qx.decorator.Object()
  password() {
    return new qx.ui.form.PasswordField();
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, textColor: "invalid", visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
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
