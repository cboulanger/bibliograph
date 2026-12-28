/**
 * The button "Extract references" with a menu of the services, and the progress of the extraction.
 *
 * Object IDs: `button`, with an entry for each service by its ID and `computer`, `progress` and `cancel`. If the item has several
 * PDFs, the entry of a service has one entry for each, by its key.
 *
 * @typedef {{id: string, label: string, description: Record<string, string>}} Service
 */
@qx.decorator.Class({
  events: {
    /** `{service, attachment}`. The attachment is null if the user has to choose a file on the computer */
    extract: "qx.event.type.Data",
    cancel: "qx.event.type.Event"
  },
  include: [qx.locale.MTranslation]
})
class ExtractButton extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    ["button", "progress", "cancel"].forEach(id => this.add(this.getQxObject(id)));
  }

  /** @returns {qx.ui.form.MenuButton} */
  @qx.decorator.Object()
  button() {
    return new qx.ui.form.MenuButton(this.tr("Extract references"), null, new qx.ui.menu.Menu());
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  progress() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  cancel() {
    const button = new qx.ui.form.Button(this.tr("Cancel")).set({ visibility: "excluded" });
    button.addListener("execute", () => this.fireEvent("cancel"));
    return button;
  }

  /**
   * Offers the services. Without any, there is no button.
   *
   * @param {Service[]} services
   * @param {Array<{key: string, name: string}>} pdfs attachments of the item
   */
  showServices(services, pdfs) {
    const button = this.getQxObject("button");
    const menu = button.getMenu();
    menu.removeAll().forEach(entry => {
      button.removeOwnedQxObject(entry);
      entry.destroy();
    });
    const add = (id, entry) => {
      menu.add(entry);
      button.addOwnedQxObject(entry, id);
    };
    for (const service of services) {
      add(service.id, this.#createEntry(service, pdfs));
    }
    if (pdfs.length) {
      const computer = new qx.ui.menu.Button(this.tr("Use a PDF from this computer"), null, null, new qx.ui.menu.Menu());
      services.forEach(service => {
        const entry = this.#createEntry(service, []);
        computer.getMenu().add(entry);
        computer.addOwnedQxObject(entry, service.id);
      });
      add("computer", computer);
    }
    button.setVisibility(services.length ? "visible" : "excluded");
  }

  /**
   * @param {{done: number, total: number, title: string}|null} running
   */
  showRunning(running) {
    this.getQxObject("button").setEnabled(!running);
    const label = this.getQxObject("progress");
    label.setVisibility(running ? "visible" : "excluded");
    this.getQxObject("cancel").setVisibility(running ? "visible" : "excluded");
    if (running) {
      const { done, total, title } = running;
      label.setValue(total ? this.tr("Reading the PDF: %1 of %2", done, total) : this.tr("Reading the PDF …"));
      label.setToolTipText(title);
    }
  }

  /**
   * @param {Service} service
   * @param {Array<{key: string, name: string}>} pdfs none: the user chooses a file on the computer
   * @returns {qx.ui.menu.Button}
   */
  #createEntry({ id, label, description }, pdfs) {
    const text = pdfs.length ? label : this.tr("%1, with a PDF from this computer …", label);
    const entry = new qx.ui.menu.Button(text);
    const hint = description[qx.locale.Manager.getInstance().getLanguage()] ?? description.en;
    if (hint) {
      entry.setToolTipText(hint);
    }
    const start = attachment => this.fireDataEvent("extract", { service: id, attachment });
    if (pdfs.length < 2) {
      entry.addListener("execute", () => start(pdfs[0]?.key ?? null));
      return entry;
    }
    entry.setMenu(new qx.ui.menu.Menu());
    for (const { key, name } of pdfs) {
      const file = new qx.ui.menu.Button(name);
      file.addListener("execute", () => start(key));
      entry.getMenu().add(file);
      entry.addOwnedQxObject(file, key);
    }
    return entry;
  }
}
