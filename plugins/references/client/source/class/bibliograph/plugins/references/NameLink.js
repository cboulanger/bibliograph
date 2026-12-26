/**
 * Shows to whom a printed name is linked. A click on the name opens the entry in a new tab, and the button beside it
 * removes the link. Only identifiers that are web addresses have an entry to open.
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.references.NameLink",
  events: { unlink: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class NameLink extends qx.ui.container.Composite {
  /** @type {string|null} */
  #pid = null;

  #link = new qx.ui.form.Button().set({ appearance: "label", alignY: "middle" });
  #unlink = new qx.ui.form.Button("×").set({ appearance: "label", cursor: "pointer", padding: [0, 4] });

  constructor() {
    super(new qx.ui.layout.HBox(4));
    this.set({ alignX: "left", allowGrowX: false, visibility: "excluded" });
    this.#unlink.setToolTipText(this.tr("Remove the link"));
    this.add(this.#link);
    this.add(this.#unlink);
    this.#link.addListener("execute", () => {
      if (NameLink.#isAddress(this.#pid)) {
        window.open(this.#pid, "_blank", "noopener");
      }
    });
    this.#unlink.addListener("execute", () => this.fireEvent("unlink"));
  }

  /** @returns {qx.ui.form.Button} the name */
  getLink() {
    return this.#link;
  }

  /** @returns {qx.ui.form.Button} removes the link */
  getUnlink() {
    return this.#unlink;
  }

  /** @returns {string|null} the identifier that is shown */
  getPid() {
    return this.#pid;
  }

  /**
   * @param {string|null|undefined} pid identifier, without one nothing is shown
   * @param {string} name that belongs to the identifier
   */
  show(pid, name) {
    this.#pid = pid ?? null;
    const isAddress = NameLink.#isAddress(this.#pid);
    this.#link.set({
      label: pid ? `→ ${name}` : "",
      toolTipText: isAddress ? this.tr("Open %1", pid) : this.#pid,
      textColor: isAddress ? "link" : null,
      cursor: isAddress ? "pointer" : "default"
    });
    this.setVisibility(pid ? "visible" : "excluded");
  }

  /**
   * Identifiers can come from imported files, so nothing but web addresses may be opened
   *
   * @param {string|null} pid
   * @returns {boolean}
   */
  static #isAddress(pid) {
    return /^https?:\/\//.test(pid ?? "");
  }
}
