/**
 * The setting for the light and the dark version of the theme.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  static SETTING = "color_scheme.choice";

  /**
   * @returns {Array<{id: string, label: string, kind: string, init: string, choices: Array<{id: string, label: string}>}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.settings)
  setting() {
    // The next user of this browser may want something else
    this.context.onStop(() => this.context.call(bibliograph.api.actions.setColorScheme, "system"));
    const choices = [
      { id: "system", label: this.tr("As in the operating system") },
      { id: "light", label: this.tr("Light") },
      { id: "dark", label: this.tr("Dark") }
    ];
    return [{ id: Plugin.SETTING, label: this.tr("Colors"), kind: "choice", init: "system", choices }];
  }

  /**
   * Until the settings are loaded, what the browser remembers stays as it is. Otherwise the colors would change twice
   *
   * @param {{values: Record<string, unknown>, loaded: boolean}} state
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.values, bibliograph.plugins.preferences.api.state.loaded)
  async apply({ values, loaded }) {
    if (loaded) {
      await this.context.call(bibliograph.api.actions.setColorScheme, values[Plugin.SETTING] ?? "system");
    }
  }
}
