/**
 * Shows a linked name in place of the fields for the printed one: the name of the entry, the printed name if it is another
 * one, and the authority files. A click on an authority file opens the entry there in a new tab.
 *
 * Object IDs: `name`, `printed`, `file-<number>` for each authority file, and `unlink`.
 */
@qx.define.Class({
  events: { unlink: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class LinkedName extends qx.ui.container.Composite {
  /** How many authority files are shown. The tooltip of the last one lists the others */
  static #SHOWN = 3;

  #label;
  #limit;
  #files = new qx.ui.container.Composite(new qx.ui.layout.HBox(4)).set({ alignY: "middle" });

  /**
   * @param {(pid: string) => string} label the name of the authority file to which an identifier belongs
   * @param {{showsAll?: boolean}} [options] `showsAll` shows any number of authority files, beside the name
   */
  constructor(label, { showsAll = false } = {}) {
    super(new qx.ui.layout.HBox(8));
    this.#label = label;
    this.#limit = showsAll ? Infinity : LinkedName.#SHOWN;
    this.set({ minHeight: 30, visibility: "excluded" });
    // In a narrow form, the printed name is cut off first
    this.add(this.getQxObject("name"), { flex: 1 });
    this.add(this.getQxObject("printed"), { flex: 1000 });
    if (!showsAll) {
      this.add(new qx.ui.core.Spacer(), { flex: 1 });
    }
    this.add(this.#files);
    this.add(this.getQxObject("unlink"));
  }

  /** @returns {qx.ui.basic.Label} the name of the entry */
  @qx.define.Object("name")
  nameLabel() {
    return new qx.ui.basic.Label().set({ font: "bold", alignY: "middle" });
  }

  /** @returns {qx.ui.basic.Label} the printed name, if it is another one */
  @qx.define.Object()
  printed() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", alignY: "middle" });
  }

  /** @returns {qx.ui.form.Button} removes the links. Only necessary if no plugin offers to edit them */
  @qx.define.Object()
  unlink() {
    const button = new qx.ui.form.Button(this.tr("Remove the links")).set({ appearance: "flat-button", alignY: "middle" });
    button.exclude();
    button.addListener("execute", () => this.fireEvent("unlink"));
    return button;
  }

  /**
   * @param {string[]} pids identifiers, without any the widget is hidden
   * @param {string} name that belongs to the identifiers
   * @param {string} printed
   */
  show(pids, name, printed) {
    const differs = Boolean(printed) && printed !== name;
    this.getQxObject("name").set({ value: name, toolTipText: name });
    this.getQxObject("printed").set({
      value: differs ? this.tr("printed: %1", printed) : "",
      toolTipText: differs ? printed : null,
      visibility: differs ? "visible" : "excluded"
    });
    this.#files.removeAll().forEach(file => {
      this.removeOwnedQxObject(file);
      file.destroy();
    });
    const { length } = pids;
    const count = length > this.#limit ? this.#limit - 1 : length;
    pids.slice(0, count).forEach(pid => this.#addFile(this.#label(pid), pid));
    if (length > count) {
      this.#addFile(`+${length - count}`, null, pids.slice(count).map(pid => `${this.#label(pid)}: ${pid}`).join(", "));
    }
    this.setVisibility(length ? "visible" : "excluded");
  }

  /**
   * @param {string} label
   * @param {string|null} pid what a click opens
   * @param {string} [toolTip] plain text
   */
  #addFile(label, pid, toolTip = pid) {
    const isAddress = LinkedName.#isAddress(pid);
    const file = new qx.ui.form.Button(label).set({
      appearance: "tag",
      alignY: "middle",
      cursor: isAddress ? "pointer" : "default",
      focusable: isAddress,
      toolTipText: isAddress ? this.tr("Open %1", pid) : toolTip
    });
    if (isAddress) {
      file.setTextColor("link");
      file.addListener("execute", () => window.open(pid, "_blank", "noopener"));
    }
    this.addOwnedQxObject(file, `file-${this.#files.getChildren().length}`);
    this.#files.add(file);
  }

  /**
   * The name of the authority file to which an identifier belongs
   *
   * @param {string} pid
   * @param {Array<{prefix: string, label: string}>} files that are known
   * @returns {string}
   */
  static fileOf(pid, files) {
    const file = files.find(({ prefix }) => pid.startsWith(prefix));
    if (file) {
      return file.label;
    }
    if (LinkedName.#isAddress(pid)) {
      return pid.split("/")[2];
    }
    // For example `urn:issn:0028-0836`
    const [scheme, kind] = pid.split(":");
    return scheme === "urn" && kind ? kind.toUpperCase() : pid;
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
