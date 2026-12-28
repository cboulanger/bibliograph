/**
 * What the plugin manager shows about a plugin: a header with its name and a switch, and tabs. The tab stays when another
 * plugin is selected. It knows neither state nor context.
 *
 * Object IDs: `title`, `enabled` for the switch, `problem` for the reason why the plugin does not run, `tabs/system`,
 * `tabs/settings` and `tabs/info` for the pages, and what is in them: `system` and `settings`, which are
 * {@link bibliograph.plugins.access_admin.Details}, and `readme`.
 *
 * @typedef {{id: string, name: string, isInstalled: boolean}} Relative another plugin
 * @typedef {{id: string, name: string, version: string, description: string, categoryLabel: string, repository: string,
 *   required: boolean, isOff: boolean, status: string, problem: string, needs: Relative[], uses: Relative[], neededBy: Relative[],
 *   python_packages: Array<{requirement: string, installed: string|null, is_met: boolean}>, node_packages: Record<string, string>}}
 *   Description `uses` has the optional dependencies, `node_packages` the versions by name
 */
@qx.decorator.Class({
  events: {
    /** The user has pressed the switch. The data are whether the plugin will be on */
    switchPlugin: "qx.event.type.Data",
    /** The user wants to see another plugin. The data are its ID */
    openPlugin: "qx.event.type.Data"
  }
})
class PluginPane extends qx.ui.container.Composite {
  /** @type {boolean} whether the switch is moved by the program */
  #isShowing = false;

  /** @type {string|null} ID of the plugin whose system information is shown */
  #shown = null;

  constructor() {
    super(new qx.ui.layout.VBox(8));
    this.exclude();
    const header = new qx.ui.container.Composite(new qx.ui.layout.HBox(10)).set({ padding: [2, 6, 0, 10] });
    header.add(this.getQxObject("title"), { flex: 1 });
    header.add(this.getQxObject("enabled"));
    this.add(header);
    this.add(this.getQxObject("problem"));
    this.add(this.getQxObject("tabs"), { flex: 1 });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  title() {
    const label = new qx.ui.basic.Label().set({ font: "headline", alignY: "middle", allowGrowX: true });
    label.getContentElement().setAttributes({ role: "heading", "aria-level": "2" });
    return label;
  }

  /** @returns {bibliograph.plugins.access_admin.Switch} */
  @qx.decorator.Object()
  enabled() {
    const widget = new bibliograph.plugins.access_admin.Switch();
    widget.addListener("changeValue", event => this.#isShowing || this.fireDataEvent("switchPlugin", event.getData()));
    return widget;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  problem() {
    const label = new qx.ui.basic.Label().set({ rich: true, wrap: true, selectable: true, padding: [0, 10] });
    label.getContentElement().setAttribute("role", "status");
    return label;
  }

  /** @returns {qx.ui.tabview.TabView} */
  @qx.decorator.Object()
  tabs() {
    const tabs = new qx.ui.tabview.TabView();
    const add = (id, label, content) => {
      const page = new qx.ui.tabview.Page(label);
      page.setLayout(new qx.ui.layout.VBox());
      content.forEach(widget => page.add(widget, { flex: widget === content[0] ? 1 : 0 }));
      tabs.add(page);
      tabs.addOwnedQxObject(page, id);
    };
    add("system", this.tr("System"), [new qx.ui.container.Scroll(this.getQxObject("system"))]);
    add("settings", this.tr("Settings"), [new qx.ui.container.Scroll(this.getQxObject("settings")), this.getQxObject("footer")]);
    add("info", this.tr("Info"), [this.getQxObject("readme")]);
    return tabs;
  }

  /** @returns {bibliograph.plugins.access_admin.Details} */
  @qx.decorator.Object()
  system() {
    return new bibliograph.plugins.access_admin.Details();
  }

  /** @returns {bibliograph.plugins.access_admin.Details} the owner of the pane adds the fields */
  @qx.decorator.Object()
  settings() {
    return new bibliograph.plugins.access_admin.Details();
  }

  /** @returns {qx.ui.container.Composite} buttons that stay visible while the settings scroll, see {@link #setFooter} */
  @qx.decorator.Object()
  footer() {
    return new qx.ui.container.Composite(new qx.ui.layout.Grow()).set({ decorator: "border-top", paddingTop: 10, visibility: "excluded" });
  }

  /** @returns {bibliograph.plugins.access_admin.ReadmeView} */
  @qx.decorator.Object()
  readme() {
    const view = new bibliograph.plugins.access_admin.ReadmeView();
    view.addListener("openPlugin", event => this.fireDataEvent("openPlugin", event.getData()));
    return view;
  }

  /** Shows nothing */
  clear() {
    this.exclude();
  }

  /**
   * Shows the header and the tab "System"
   *
   * @param {Description} plugin
   */
  showPlugin(plugin) {
    this.show();
    const { name, version, isOff, required, problem } = plugin;
    this.getQxObject("title").setValue(name);
    const toggle = this.getQxObject("enabled");
    this.#isShowing = true;
    toggle.setValue(!isOff);
    this.#isShowing = false;
    // Without a valid manifest there is no version, and the server cannot start the plugin
    toggle.setEnabled(!required && Boolean(version));
    toggle.setToolTipText(required ? this.tr("This plugin is always switched on.") : null);
    toggle.setShowToolTipWhenDisabled(true);
    toggle.setAriaLabel(this.tr("Switch on “%1”", name).toString());
    this.getQxObject("problem").set({
      value: qx.bom.String.escape(problem),
      textColor: isOff ? "text-muted" : "invalid",
      visibility: problem ? "visible" : "excluded"
    });
    this.#showSystem(plugin);
  }

  /**
   * @param {qx.ui.core.Widget|null} buttons
   */
  setFooter(buttons) {
    const footer = this.getQxObject("footer");
    footer.removeAll().forEach(widget => widget.destroy());
    if (buttons) {
      footer.add(buttons);
    }
    footer.setVisibility(buttons ? "visible" : "excluded");
  }

  /**
   * @param {Description} plugin
   */
  #showSystem(plugin) {
    const { id, version, description, categoryLabel, repository, required, isOff, status, needs, uses, neededBy } = plugin;
    const details = this.getQxObject("system");
    // Lists of packages are folded when another plugin is selected, not when the same one is shown again
    const lists = ["python-packages", "node-packages"];
    const open = id === this.#shown ? lists.filter(name => details.getQxObject(name)?.isOpen()) : [];
    this.#shown = id;
    const addText = (field, label, text) =>
      details.addField(field, label, new qx.ui.basic.Label(text).set({ selectable: true }));
    details.clear();
    details.addText(description);
    const state = isOff ? this.tr("Switched off") : status === "running" ? this.tr("Running") : this.tr("Does not run");
    addText("status", this.tr("Status"), required ? this.tr("%1, always switched on", state) : state);
    if (version) {
      addText("version", this.tr("Version"), version);
    }
    addText("id", this.tr("ID"), id);
    addText("category", this.tr("Category"), categoryLabel);
    if (repository) {
      details.addLink("repository", this.tr("Source code"), repository);
    }
    this.#addRelatives("needs", this.tr("Needs"), needs);
    this.#addRelatives("uses", this.tr("Uses, if switched on"), uses);
    this.#addRelatives("needed-by", this.tr("Needed by"), neededBy);
    this.#addPackages(plugin);
    open.forEach(name => details.getQxObject(name)?.setOpen(true));
  }

  /**
   * Adds the packages of others that the plugin uses
   *
   * @param {Description} plugin
   */
  #addPackages({ python_packages: python, node_packages: node }) {
    const add = (id, label, packages) => {
      if (packages.length) {
        this.getQxObject("system").addField(id, label, new bibliograph.plugins.access_admin.PackageList(packages), true);
      }
    };
    const describe = ({ requirement, installed, is_met: isMet }) => ({
      name: requirement,
      note: !installed ? this.tr("Not installed") : isMet ? this.tr("Installed: %1", installed) : this.tr("Wrong version: %1", installed),
      isUnmet: !isMet
    });
    add("python-packages", this.tr("Python packages"), python.map(describe));
    // The browser gets them with the client of the plugin, so nothing has to be installed on the server
    const included = Object.entries(node).map(([name, version]) => ({ name: `${name} ${version}`, note: this.tr("Part of the client"), isUnmet: false }));
    add("node-packages", this.tr("Node packages"), included);
  }

  /**
   * Adds a button for each of several other plugins
   *
   * @param {string} id
   * @param {string|qx.locale.LocalizedString} label
   * @param {Relative[]} relatives
   */
  #addRelatives(id, label, relatives) {
    if (!relatives.length) {
      return;
    }
    const row = new qx.ui.container.Composite(new qx.ui.layout.Flow(6, 6));
    for (const { id: plugin, name, isInstalled } of relatives) {
      const button = new qx.ui.form.Button(isInstalled ? name : this.tr("%1 (not installed)", name));
      button.setEnabled(isInstalled);
      button.addListener("execute", () => this.fireDataEvent("openPlugin", plugin));
      row.add(button);
      row.addOwnedQxObject(button, plugin);
    }
    this.getQxObject("system").addField(id, label, row);
  }
}
