/**
 * The button "Recognize text …" below the list of attachments, and the progress of the recognition.
 *
 * Object IDs: `button`, `progress` and `cancel`. The plugin adds `dialog` while it asks for the languages.
 */
@qx.decorator.Class({
  events: {
    recognize: "qx.event.type.Event",
    cancel: "qx.event.type.Event"
  },
  include: [qx.locale.MTranslation]
})
class RecognizeButton extends qx.ui.container.Composite {
  constructor() {
    super(new qx.ui.layout.HBox(4).set({ alignY: "middle" }));
    ["button", "progress", "cancel"].forEach(id => this.add(this.getQxObject(id)));
    this.showRunning(null);
  }

  /** @returns {qx.ui.toolbar.Button} */
  @qx.decorator.Object()
  button() {
    const label = this.tr("Recognize text …");
    const button = new qx.ui.toolbar.Button(label, "@BootstrapIcons/body-text/16").set({ showFeatures: "icon", toolTipText: label });
    button.addListener("execute", () => this.fireEvent("recognize"));
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  progress() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted" });
  }

  /** @returns {qx.ui.toolbar.Button} */
  @qx.decorator.Object()
  cancel() {
    const label = this.tr("Stop the text recognition");
    const button = new qx.ui.toolbar.Button(label, "@BootstrapIcons/x-lg/14").set({ showFeatures: "icon", toolTipText: label });
    button.addListener("execute", () => this.fireEvent("cancel"));
    return button;
  }

  /**
   * @param {{name: string, done: number, total: number}|null} running
   */
  showRunning(running) {
    this.getQxObject("button").setVisibility(running ? "excluded" : "visible");
    ["progress", "cancel"].forEach(id => this.getQxObject(id).setVisibility(running ? "visible" : "excluded"));
    if (running) {
      const { name, done, total } = running;
      const text = total ? this.tr("Recognizing: %1 of %2", done, total) : this.tr("Recognizing text …");
      this.getQxObject("progress").set({ value: text, toolTipText: name });
    }
  }
}
