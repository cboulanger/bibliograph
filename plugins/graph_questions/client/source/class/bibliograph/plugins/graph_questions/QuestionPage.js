/**
 * The page for questions in natural language. Object IDs: `question`, `ask` and `message`. The event `ask` has the question.
 */
@qx.decorator.Class({ events: { ask: "qx.event.type.Data" } })
class QuestionPage extends qx.ui.tabview.Page {
  constructor() {
    super(qx.locale.Manager.tr("In your own words"));
    this.setLayout(new qx.ui.layout.VBox(8));
    this.add(this.getQxObject("question"), { flex: 1 });
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    row.add(this.getQxObject("ask"));
    row.add(this.getQxObject("message"), { flex: 1 });
    this.add(row);
  }

  /** @returns {qx.ui.form.TextArea} */
  @qx.decorator.Object()
  question() {
    const area = new qx.ui.form.TextArea().set({
      minHeight: 60,
      maxLength: 2000,
      placeholder: this.tr("For example: Who has cited works by Max Weber since 2000?")
    });
    area.addListener("keydown", event => {
      if (event.getKeyIdentifier() === "Enter" && event.isCtrlOrCommandPressed()) {
        event.preventDefault();
        this.#ask();
      }
    });
    return area;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("ask")
  askButton() {
    const button = new qx.ui.form.Button(this.tr("Ask"), "@BootstrapIcons/chat-square-text/16").set({
      appearance: "primary-button",
      toolTipText: this.tr("Ctrl+Enter")
    });
    button.addListener("execute", () => this.#ask());
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  message() {
    const hint = this.tr("A language model translates the question into a query. Only the question is sent to it, nothing from the library.");
    return new qx.ui.basic.Label(hint).set({ rich: true, wrap: true, selectable: true, allowGrowX: true, textColor: "text-muted" });
  }

  /**
   * @param {string} text
   * @param {{isError?: boolean, isWorking?: boolean}} [options]
   */
  showMessage(text, { isError = false, isWorking = false } = {}) {
    this.getQxObject("ask").setEnabled(!isWorking);
    this.getQxObject("message").set({
      value: qx.bom.String.escape(String(text)),
      textColor: isError ? "invalid" : "text-muted"
    });
  }

  /** Announces the question */
  #ask() {
    const text = (this.getQxObject("question").getValue() ?? "").trim();
    if (text && this.getQxObject("ask").getEnabled()) {
      this.fireDataEvent("ask", text);
    }
  }
}
