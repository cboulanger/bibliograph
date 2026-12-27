/**
 * A switch: a check box that looks like the switch of a device, for something that changes at once. For screen readers it is a
 * switch too. It has no label, so give it a name with `setAriaLabel`.
 */
@qx.decorator.Class()
class Switch extends qx.ui.form.CheckBox {
  static WIDTH = 40;

  static HEIGHT = 22;

  /** Between the edge and the knob */
  static GAP = 3;

  /** Space for the outline that shows the focus. The widget cuts off what is outside of it */
  static OUTLINE = 4;

  #track = new qx.ui.container.Composite(new qx.ui.layout.Canvas());

  #knob = new qx.ui.core.Widget();

  constructor() {
    super();
    const { WIDTH: width, HEIGHT: height, GAP } = Switch;
    const size = height - 2 * GAP;
    // The appearance of a check box would add its icon
    this.set({ appearance: "atom", allowGrowY: false, alignY: "middle", padding: Switch.OUTLINE });
    this.setAriaRole("switch");
    this.#knob.set({ anonymous: true, width: size, height: size, backgroundColor: "text-on-primary" });
    this.#knob.getContentElement().setStyles({ borderRadius: `${size / 2}px`, transition: "left 0.15s" });
    this.#track.set({ anonymous: true, width, height, minWidth: width, minHeight: height });
    this.#track.getContentElement().setStyles({ borderRadius: `${height / 2}px`, transition: "background-color 0.15s" });
    this.#track.add(this.#knob, { top: GAP, left: GAP });
    this._add(this.#track);
    ["changeValue", "changeEnabled", "focus", "blur"].forEach(type => this.addListener(type, () => this.#update()));
    this.#update();
  }

  /**
   * @param {string} name for screen readers
   */
  setAriaLabel(name) {
    this.getContentElement().setAttribute("aria-label", name);
  }

  /** Shows the state */
  #update() {
    const { WIDTH, HEIGHT, GAP } = Switch;
    const [isOn, isEnabled] = [Boolean(this.getValue()), this.getEnabled()];
    this.#knob.setLayoutProperties({ left: isOn ? WIDTH - HEIGHT + GAP : GAP });
    const color = isOn ? (isEnabled ? "checked" : "primary-disabled") : isEnabled ? "border-input-hovered" : "border-input";
    this.#track.setBackgroundColor(color);
    this.setCursor(isEnabled ? "pointer" : "default");
    const focus = qx.theme.manager.Color.getInstance().resolve("focus");
    this.#track.getContentElement().setStyles({
      outline: this.hasState("focused") ? `2px solid ${focus}` : "none",
      outlineOffset: "2px"
    });
  }
}
