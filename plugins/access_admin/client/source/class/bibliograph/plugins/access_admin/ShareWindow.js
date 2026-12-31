/* global qxl */
/**
 * Shows who can reach a library, and lets its managers share it with others. Every change applies at once. The widgets are in
 * `ShareWindow.xml`: `username`, `role`, `add`, `problem`, `people`, `notice` and `close`. `people` owns a row for each user, with
 * `role-<login name>` and `remove-<login name>`, and `owner`.
 *
 * @typedef {{username: string, name: string}} Person
 * @typedef {{owner: Person|null, people: Array<Person & {role: string}>, projects: string[], other_projects: number,
 *   can_hand_over: boolean, notice: Record<string, string>}} Sharing
 */
@qx.define.Class()
class ShareWindow extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.access_admin.markup.ShareWindow;

  /** @type {string} login name of the user who looks at this */
  #username;

  /** @type {(username: string, role: string|null) => Promise<void>} */
  #setRole;

  /** @type {Sharing|null} */
  #sharing = null;

  /** @type {qx.ui.core.Widget[]} those with an object ID below `people` */
  #named = [];

  /**
   * @param {object} options
   * @param {string} options.name of the library
   * @param {string} options.username login name of the user who looks at this
   * @param {(username: string, role: string|null) => Promise<void>} options.setRole gives a user the role "viewer", "editor",
   *   "manager" or "owner", or none. The caller then calls {@link #showSharing}. An error is shown here
   */
  constructor({ name, username, setRole }) {
    super();
    this.#username = username;
    this.#setRole = setRole;
    this.getQxObject("window").setCaption(this.tr("Share “%1”", name));
    this.getQxObject("username").getContentElement().setAttribute("aria-label", this.tr("Login name").toString());
  }

  /**
   * Adds the user whose name was entered. Enter in the field does the same
   *
   * @override
   * @returns {Promise<void>}
   */
  async submit() {
    const field = this.getQxObject("username");
    const username = (field.getValue() ?? "").trim();
    if (username && (await this.#change(username, this.getQxObject("role").getSelection()[0].getModel()))) {
      field.setValue("");
      field.focus();
    }
  }

  /**
   * @param {Sharing} sharing
   */
  showSharing(sharing) {
    this.#sharing = sharing;
    const { owner, people, projects, other_projects: others } = sharing;
    const notice = bibliograph.api.localize(sharing.notice);
    this.getQxObject("notice").set({ value: qx.bom.String.escape(notice), visibility: notice ? "visible" : "excluded" });
    const container = this.getQxObject("people");
    this.#named.forEach(widget => container.removeOwnedQxObject(widget));
    this.#named = [];
    container.removeAll().forEach(widget => widget.destroy());
    if (owner) {
      this.#addRow(this.#createPerson(owner), [this.#createNote(this.tr("Owner"), "owner")]);
    }
    people.forEach(person => this.#addRow(this.#createPerson(person), this.#createControls(person)));
    projects.forEach(name => {
      this.#addRow(new qx.ui.basic.Label(this.tr("Members of the project “%1”", name)), [this.#createNote(this.tr("As in the project"))]);
    });
    if (others) {
      const text = this.trn("Members of another project", "Members of %1 other projects", others, others);
      this.#addRow(new qx.ui.basic.Label(text), [this.#createNote(this.tr("As in the project"))]);
    }
    if (!container.hasChildren()) {
      this.#addRow(this.#createNote(this.tr("Nobody can open this library yet.")), []);
    }
  }

  /**
   * @param {string} username
   * @param {string|null} role
   * @returns {Promise<boolean>} whether it was changed
   */
  async #change(username, role) {
    const problem = this.getQxObject("problem");
    problem.exclude();
    try {
      await this.#setRole(username, role);
      return true;
    } catch (error) {
      if (!this.isDisposed()) {
        problem.set({ value: qx.bom.String.escape(error.message), visibility: "visible" });
        // The boxes show again what is stored
        this.showSharing(this.#sharing);
      }
      return false;
    }
  }

  /**
   * @param {qx.ui.core.Widget} left
   * @param {qx.ui.core.Widget[]} right
   */
  #addRow(left, right) {
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(6)).set({ decorator: "border-top", padding: [6, 0] });
    row.add(left.set({ alignY: "middle", allowGrowX: true }), { flex: 1 });
    right.forEach(widget => row.add(widget.set({ alignY: "middle" })));
    this.getQxObject("people").add(row);
  }

  /**
   * @param {Person} person
   * @returns {qx.ui.basic.Label} the name with the login name below it
   */
  #createPerson({ username, name }) {
    const { escape } = qx.bom.String;
    const label = username === this.#username ? this.tr("%1 (you)", escape(name)) : escape(name);
    return new qx.ui.basic.Label(`${label}<br><small style="opacity: 0.7">${escape(username)}</small>`).set({ rich: true });
  }

  /**
   * @param {string} text
   * @param {string} [id]
   * @returns {qx.ui.basic.Label}
   */
  #createNote(text, id) {
    const label = new qx.ui.basic.Label(text).set({ textColor: "text-muted" });
    return id ? this.#own(label, id) : label;
  }

  /**
   * @param {Person & {role: string}} person
   * @returns {qx.ui.core.Widget[]}
   */
  #createControls({ username, name, role }) {
    const roles = new qx.ui.form.SelectBox().set({ width: 110 });
    const labels = { viewer: this.tr("View"), editor: this.tr("Edit"), manager: this.tr("Manage") };
    if (this.#sharing.can_hand_over) {
      labels.owner = this.tr("Owner");
    }
    Object.entries(labels).forEach(([value, label]) => roles.add(new qx.ui.form.ListItem(label, null, value)));
    roles.setModelSelection([role]);
    roles.addListener("changeSelection", event => this.#change(username, event.getData()[0].getModel()));
    const remove = new qx.ui.form.Button(null, "@BootstrapIcons/x-lg/14").set({ toolTipText: this.tr("Share no longer with %1", name) });
    remove.getContentElement().setAttribute("aria-label", String(remove.getToolTipText()));
    remove.addListener("execute", () => this.#change(username, null));
    return [this.#own(roles, `role-${username}`), this.#own(remove, `remove-${username}`)];
  }

  /**
   * @template {qx.ui.core.Widget} W
   * @param {W} widget
   * @param {string} id
   * @returns {W}
   */
  #own(widget, id) {
    this.getQxObject("people").addOwnedQxObject(widget, id);
    this.#named.push(widget);
    return widget;
  }
}
