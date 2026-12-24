/**
 * The client side: the window with the settings, and the choice of the language.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.preferences.Plugin" })
class Plugin extends bibliograph.Plugin {
  static state = bibliograph.plugins.preferences.api.state;

  static LANGUAGE = "preferences.language";

  /** @type {string} language of the browser */
  #browserLocale = qx.locale.Manager.getInstance().getLocale();

  /** @type {Map<string, {setting: Record<string, unknown>, widget: qx.ui.core.Widget}>} fields by the IDs of the settings */
  #fields = new Map();

  /** Whether the program is filling in the fields */
  #filling = false;

  /**
   * @returns {Array<{id: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.toolbar)
  buttons() {
    const open = this.context.command({ label: this.tr("Settings"), execute: () => this.window.open() });
    const button = new qx.ui.toolbar.Button(null, null, open);
    this.window = new qx.ui.window.Window(this.tr("Settings")).set({
      layout: new qx.ui.layout.Grow(),
      width: 500,
      height: 400,
      showMinimize: false,
      contentPadding: 10
    });
    this.window.addListener("appear", () => this.window.center());
    this.tabs = new qx.ui.tabview.TabView();
    this.window.add(this.tabs);
    this.window.addOwnedQxObject(this.tabs, "tabs");
    button.addOwnedQxObject(this.window, "window");
    this.context.onStop(() => this.window.destroy());
    return [{ id: "preferences", widget: button, order: 100 }];
  }

  /**
   * @returns {Array<{id: string, label: string, kind: string, init: string, choices: Array<{id: string, label: string}>}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.settings)
  language() {
    const choices = [
      { id: "auto", label: this.tr("As in the browser") },
      { id: "en", label: "English" },
      { id: "de", label: "Deutsch" }
    ];
    return [{ id: Plugin.LANGUAGE, label: this.tr("Language"), kind: "choice", init: "auto", choices }];
  }

  /** Shows the contributions of other plugins, which may come and go */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchContributions() {
    const { points } = bibliograph.plugins.preferences.api;
    this.general = new qx.ui.tabview.Page(this.tr("General"));
    this.general.setLayout(new qx.ui.layout.Grid(10, 8));
    this.tabs.add(this.general);
    this.context.watch(points.settings, settings => this.#showSettings(settings));
    /** @type {Array<{contribution: {widget: qx.ui.core.Widget}, page: qx.ui.tabview.Page}>} */
    let shown = [];
    this.context.watch(points.sections, sections => {
      shown.filter(({ contribution }) => !sections.includes(contribution)).forEach(({ contribution, page }) => {
        this.tabs.removeOwnedQxObject(contribution.widget);
        page.destroy();
      });
      shown = shown.filter(({ contribution }) => sections.includes(contribution));
      for (const contribution of sections.filter(section => !shown.some(entry => entry.contribution === section))) {
        const page = new qx.ui.tabview.Page(contribution.label);
        page.setLayout(new qx.ui.layout.Grow());
        page.add(contribution.widget);
        this.tabs.add(page);
        this.tabs.addOwnedQxObject(contribution.widget, contribution.id);
        shown.push({ contribution, page });
      }
    });
  }

  /**
   * A value that is `loaded` would be at its default for a moment, and the language would change twice
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  @bibliograph.annotation.on(bibliograph.plugins.preferences.api.events.changed)
  async update() {
    await this.context.call(bibliograph.plugins.preferences.api.actions.reload);
  }

  /**
   * @param {{values: Record<string, unknown>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.values)
  showValues({ values }) {
    this.#filling = true;
    this.#fields.forEach(({ setting, widget }, id) => {
      const value = values[id] ?? setting.init;
      if (setting.kind === "choice") {
        widget.setModelSelection([value]);
      } else {
        widget.setValue(value);
      }
    });
    this.#filling = false;
  }

  /**
   * @param {{values: Record<string, unknown>}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.values)
  switchLanguage({ values }) {
    const language = values[Plugin.LANGUAGE] ?? "auto";
    const locale = language === "auto" ? this.#browserLocale : language;
    if (qx.locale.Manager.getInstance().getLocale() !== locale) {
      qx.locale.Manager.getInstance().setLocale(locale);
    }
  }

  /**
   * @param {Record<string, unknown>} values
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.preferences.api.actions.set)
  async set(values) {
    await this.context.request("set_values", { body: { values } });
    await this.context.call(bibliograph.plugins.preferences.api.actions.reload);
  }

  /**
   * @param {{set: Function}} helpers
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.preferences.api.actions.reload)
  async reload({ set }) {
    set({ values: await this.context.request("get_values") });
  }

  /**
   * @param {Array<{id: string, label: string, kind: string, init: unknown, choices?: Array<{id: string, label: string}>}>} settings
   */
  #showSettings(settings) {
    this.#fields.forEach(({ widget }) => this.tabs.removeOwnedQxObject(widget));
    this.#fields.clear();
    this.general.removeAll().forEach(widget => widget.destroy());
    settings.forEach((setting, row) => {
      const widget = this.#createField(setting);
      this.general.add(new qx.ui.basic.Label(setting.label).set({ alignY: "middle" }), { row, column: 0 });
      this.general.add(widget, { row, column: 1 });
      this.tabs.addOwnedQxObject(widget, setting.id);
      this.#fields.set(setting.id, { setting, widget });
    });
    this.showValues({ values: this.context.get(bibliograph.plugins.preferences.api.state.values) });
  }

  /**
   * @param {{id: string, kind: string, choices?: Array<{id: string, label: string}>}} setting
   * @returns {qx.ui.core.Widget}
   */
  #createField({ id, kind, choices }) {
    const change = async value => {
      if (this.#filling) {
        return;
      }
      try {
        await this.context.call(bibliograph.plugins.preferences.api.actions.set, { [id]: value });
      } catch (error) {
        if (!this.context.signal.aborted) {
          await this.context.dialogs.alert(error.message);
        }
      }
    };
    if (kind === "choice") {
      const box = new qx.ui.form.SelectBox().set({ width: 200 });
      choices.forEach(choice => box.add(new qx.ui.form.ListItem(choice.label, null, choice.id)));
      box.addListener("changeSelection", event => change(event.getData()[0]?.getModel()));
      return box;
    }
    const field = kind === "boolean" ? new qx.ui.form.CheckBox() : new qx.ui.form.TextField().set({ width: 200 });
    field.addListener("changeValue", event => change(event.getData()));
    return field;
  }
}
