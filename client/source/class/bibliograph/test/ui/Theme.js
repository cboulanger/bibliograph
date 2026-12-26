/**
 * Mistakes in a theme show only when a widget with the right state appears, so these tests look at all of it.
 */
@qx.decorator.Class({ name: "bibliograph.test.ui.Theme" })
class Theme extends qx.dev.unit.TestCase {
  /** Combinations matter less than the states themselves */
  static STATES = [
    "active", "barBottom", "barLeft", "barRight", "barTop", "checked", "contextmenu", "copy", "disabled", "dragover", "focused",
    "horizontal", "hovered", "invalid", "lastMonth", "lead", "maximized", "move", "nextMonth", "nextYear", "opened",
    "otherMonth", "pressed", "readonly", "selected", "showingPlaceholder", "sorted", "submenu", "today", "undetermined", "vertical"
  ];

  /** Text and the areas on which it stands */
  static READABLE = {
    text: ["background", "background-application", "background-pane", "background-hovered", "background-pressed", "background-selected"],
    "text-muted": ["background", "background-application", "background-pane", "background-header"],
    "text-placeholder": ["background"],
    "text-selected": ["background-selected", "background-selected-hovered"],
    "text-on-primary": ["primary", "primary-hovered", "primary-pressed"],
    "text-on-invalid": ["invalid-background"],
    "tooltip-text": ["tooltip"],
    checked: ["background", "background-application", "background-pane"],
    invalid: ["background", "background-application", "background-pane"],
    link: ["background", "background-application", "background-pane"]
  };

  /** Widgets that qooxdoo 8 has moved to a package, which the test runner uses. It adds them to qooxdoo's own themes */
  static PACKAGES = /^(treevirtual|virtual-|row-layer|column-layer|group-item|cell|list-search-highlight)/;

  /** Widgets by their appearance */
  static WIDGETS = {
    datechooser: qx.ui.control.DateChooser,
    button: qx.ui.form.Button,
    checkbox: qx.ui.form.CheckBox,
    combobox: qx.ui.form.ComboBox,
    datefield: qx.ui.form.DateField,
    list: qx.ui.form.List,
    listitem: qx.ui.form.ListItem,
    menubutton: qx.ui.form.MenuButton,
    radiobutton: qx.ui.form.RadioButton,
    selectbox: qx.ui.form.SelectBox,
    slider: qx.ui.form.Slider,
    spinner: qx.ui.form.Spinner,
    splitbutton: qx.ui.form.SplitButton,
    textarea: qx.ui.form.TextArea,
    textfield: qx.ui.form.TextField,
    "toggle-button": qx.ui.form.ToggleButton,
    groupbox: qx.ui.groupbox.GroupBox,
    progressbar: qx.ui.indicator.ProgressBar,
    "menu-button": qx.ui.menu.Button,
    "menu-checkbox": qx.ui.menu.CheckBox,
    menu: qx.ui.menu.Menu,
    "menu-radiobutton": qx.ui.menu.RadioButton,
    "menu-separator": qx.ui.menu.Separator,
    popup: qx.ui.popup.Popup,
    root: qx.ui.root.Application,
    splitpane: qx.ui.splitpane.Pane,
    table: qx.ui.table.Table,
    tabview: qx.ui.tabview.TabView,
    "toolbar-button": qx.ui.toolbar.Button,
    "toolbar-menubutton": qx.ui.toolbar.MenuButton,
    "toolbar-separator": qx.ui.toolbar.Separator,
    "toolbar-splitbutton": qx.ui.toolbar.SplitButton,
    toolbar: qx.ui.toolbar.ToolBar,
    tooltip: qx.ui.tooltip.ToolTip,
    tree: qx.ui.tree.Tree,
    "tree-file": qx.ui.tree.TreeFile,
    "tree-folder": qx.ui.tree.TreeFolder,
    window: qx.ui.window.Window
  };

  testBothVersionsHaveTheSameColors() {
    const [light, dark] = [qxl.bootlace.Light, qxl.bootlace.Dark].map(({ meta }) => this.#all(meta.color.colors));
    this.assertTrue(Object.keys(light).length > 50);
    this.assertArrayEquals(Object.keys(light), Object.keys(dark));
    for (const [name, value] of [...Object.entries(light), ...Object.entries(dark)]) {
      this.assertMatch(value, /^(#[0-9a-f]{6}|rgba\([\d., ]+\)|transparent)$/, `${name}: ${value}`);
    }
  }

  testTextIsReadable() {
    for (const { title, meta } of [qxl.bootlace.Light, qxl.bootlace.Dark]) {
      const { colors } = meta.color;
      for (const [text, areas] of Object.entries(Theme.READABLE)) {
        for (const area of areas) {
          // qx.util.ColorUtil.contrast adds 0.5 instead of 0.05 to one of the values
          const [darker, lighter] = [text, area].map(name => qx.util.ColorUtil.luminance(colors[name])).sort((a, b) => a - b);
          const contrast = (lighter + 0.05) / (darker + 0.05);
          this.assertTrue(contrast >= 4.5, `${title}: ${text} on ${area} has a contrast of ${contrast.toFixed(2)}`);
        }
      }
    }
  }

  testEverythingHasAnAppearance() {
    const appearances = this.#all(qxl.bootlace.theme.Appearance.appearances);
    const missing = Object.keys(this.#all(qx.theme.simple.Appearance.appearances)).filter(
      id => !(id in appearances) && !Theme.PACKAGES.test(id)
    );
    this.assertArrayEquals([], missing);
  }

  testAllNamesExist() {
    const colors = this.#all(qxl.bootlace.theme.ColorLight.colors);
    const decorations = this.#all(qxl.bootlace.theme.Decoration.decorations);
    const fonts = this.#all(qxl.bootlace.theme.Font.fonts);
    const problems = new Set();
    const check = (where, key, value, known) => {
      if (value !== undefined && value !== null && !(value in known)) {
        problems.add(`${where}, ${key}: ${value}`);
      }
    };
    for (const [id, decoration] of Object.entries(decorations)) {
      const style = decoration.style ?? {};
      check(id, "include", decoration.include, decorations);
      Object.keys(style).filter(key => /color/i.test(key)).forEach(key => check(id, key, style[key], { ...colors, transparent: true }));
    }
    for (const id of Object.keys(this.#all(qxl.bootlace.theme.Appearance.appearances))) {
      for (const states of this.#states()) {
        const style = this.#style(id, states);
        ["textColor", "backgroundColor", "blockerColor"].forEach(key => check(id, key, style[key], colors));
        check(id, "decorator", style.decorator, decorations);
        check(id, "font", style.font, fonts);
        ["icon", "iconOpened", "source", "sortIcon"].forEach(key => this.#checkIcon(problems, id, style[key]));
      }
    }
    Object.entries(this.#all(qxl.bootlace.theme.Icon.aliases))
      .filter(([, target]) => target.startsWith("@"))
      .forEach(([name, target]) => this.#checkIcon(problems, name, target));
    this.assertArrayEquals([], [...problems]);
  }

  testWidgetsHaveTheProperties() {
    const problems = new Set();
    for (const [id, clazz] of Object.entries(Theme.WIDGETS)) {
      const properties = qx.util.PropertyUtil.getAllProperties(clazz);
      for (const states of this.#states()) {
        for (const key of Object.keys(this.#style(id, states))) {
          const property = properties[key];
          if (!property || (property instanceof qx.core.property.Property && !property.isThemeable())) {
            problems.add(`${clazz.classname}: ${key}`);
          }
        }
      }
    }
    this.assertArrayEquals([], [...problems]);
  }

  /**
   * qooxdoo keeps the entries of a theme in a prototype, where Object.keys does not find them
   *
   * @template T
   * @param {Record<string, T>} entries
   * @returns {Record<string, T>}
   */
  #all(entries) {
    const all = {};
    for (const name in entries) {
      all[name] = entries[name];
    }
    return all;
  }

  /** @returns {Array<Record<string, boolean>>} */
  #states() {
    return [{}, ...Theme.STATES.map(state => ({ [state]: true })), { selected: true, disabled: true }, { focused: true, invalid: true }];
  }

  /**
   * @param {string} id
   * @param {Record<string, boolean>} states
   * @returns {Record<string, unknown>}
   */
  #style(id, states) {
    return qx.theme.manager.Appearance.getInstance().styleFrom(id, states, qxl.bootlace.theme.Appearance) ?? {};
  }

  /**
   * @param {Set<string>} problems
   * @param {string} where
   * @param {string|undefined} icon
   */
  #checkIcon(problems, where, icon) {
    if (!icon) {
      return;
    }
    // A glyph of a font is named with its size, which is not part of the name of the resource; a file is not
    const name = icon.startsWith("@") ? icon.slice(0, icon.lastIndexOf("/")) : icon;
    if (!qx.util.ResourceManager.getInstance().has(name)) {
      problems.add(`${where}: ${icon}`);
    }
  }
}
