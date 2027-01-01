/**
 * The part of the login page where somebody who has come from another site creates an account, see {@link bibliograph.ui.Login}.
 *
 * Object IDs: `username`, `name`, `email`, `message` for the reason why it has failed, `submit` and `back`.
 */
@qx.define.Class({ events: { submit: "qx.event.type.Data", back: "qx.event.type.Event" } })
class NewAccount extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.VBox(10));
    this.add(this.getQxObject("notice"));
    const labels = { username: this.tr("User name"), name: this.tr("Name"), email: this.tr("Email (optional)") };
    for (const [id, label] of Object.entries(labels)) {
      this.add(new qx.ui.basic.Label(label).set({ buddy: this.getQxObject(id) }));
      this.add(this.getQxObject(id));
    }
    ["message", "submit", "back"].forEach(id => this.add(this.getQxObject(id)));
  }

  /**
   * Fills in what the other site has said
   *
   * @param {{site: string, username: string}} arrival
   */
  start({ site, username }) {
    this.getQxObject("notice").setValue(
      this.tr("Bibliograph stores your number and user name in %1 with your account. It gets no access to your libraries in %1 by this.", site)
    );
    this.getQxObject("username").setValue(username);
    this.getQxObject("name").setValue(username);
    this.getQxObject("email").resetValue();
    this.showMessage("");
  }

  /**
   * @param {string} text why it has failed, or empty. The user can try again
   */
  showMessage(text) {
    this.getQxObject("message").set({ value: text, visibility: text ? "visible" : "excluded" });
    this.getQxObject("submit").setEnabled(true);
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  notice() {
    return new qx.ui.basic.Label().set({ rich: true });
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.define.Object()
  username() {
    return new qx.ui.form.TextField().set({ maxLength: 200 });
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.define.Object("name")
  nameField() {
    return new qx.ui.form.TextField().set({ maxLength: 200 });
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.define.Object()
  email() {
    return new qx.ui.form.TextField().set({ maxLength: 200 });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, textColor: "invalid", visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  submit() {
    const button = new qx.ui.form.Button(this.tr("Create an account")).set({ appearance: "primary-button" });
    button.addListener("execute", () => {
      button.setEnabled(false);
      const [username, name, email] = ["username", "name", "email"].map(id => this.getQxObject(id).getValue() ?? "");
      this.fireDataEvent("submit", { username, name, email });
    });
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  back() {
    const button = new qx.ui.form.Button(this.tr("Back"));
    button.addListener("execute", () => this.fireEvent("back"));
    return button;
  }
}
