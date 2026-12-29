/**
 * A text that does something when it is clicked, also with the keyboard.
 */
@qx.define.Class({ events: { execute: "qx.event.type.Event" } })
class TextLink extends qx.ui.basic.Label {
  /**
   * @param {string} [text]
   */
  constructor(text) {
    super(text);
    this.set({ textColor: "link", cursor: "pointer", focusable: true, allowGrowX: false });
    this.getContentElement().setAttribute("role", "button");
    this.addListener("tap", () => this.fireEvent("execute"));
    this.addListener("keypress", event => {
      if (["Enter", "Space"].includes(event.getKeyIdentifier())) {
        event.preventDefault();
        this.fireEvent("execute");
      }
    });
  }
}
