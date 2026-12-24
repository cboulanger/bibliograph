/**
 * Switches between the light and the dark version, and follows the setting of the operating system if wanted.
 *
 * ```js
 * qxl.bootlace.ColorScheme.getInstance().setChoice("dark");
 * ```
 *
 * Create the instance at the start of the application, before the first widget, so that nothing is drawn twice.
 */
@qx.decorator.Class({ name: "qxl.bootlace.ColorScheme", type: "singleton" })
class ColorScheme extends qx.core.Object {
  /** What the user wants: "system" follows the operating system or browser */
  @qx.decorator.Property({ check: ["system", "light", "dark"], init: "system", apply: "_update", event: "changeChoice" })
  accessor choice;

  /** The version in use, "light" or "dark" */
  @qx.decorator.Property({ check: ["light", "dark"], nullable: true, init: null, apply: "_applyActive", event: "changeActive" })
  accessor active;

  /** @type {MediaQueryList} */
  #system = window.matchMedia("(prefers-color-scheme: dark)");

  constructor() {
    super();
    this.#system.addEventListener("change", () => this._update());
    this._update();
  }

  /** Follows the choice and the system */
  _update() {
    const choice = this.getChoice();
    this.setActive(choice === "system" ? (this.#system.matches ? "dark" : "light") : choice);
  }

  /**
   * @param {"light"|"dark"} active
   */
  _applyActive(active) {
    qx.theme.manager.Meta.getInstance().setTheme(active === "dark" ? qxl.bootlace.Dark : qxl.bootlace.Light);
    // For what the browser draws itself, such as native scroll bars
    document.documentElement.style.colorScheme = active;
  }
}
