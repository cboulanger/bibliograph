/**
 * A project: a header with its name, which shows and hides the content, and the tree of its libraries.
 *
 * Object IDs: `toggle`, `collapse` and `tree`.
 */
@qx.decorator.Class({
  name: "bibliograph.plugins.folders.ProjectPanel",
  include: [qx.locale.MTranslation]
})
class ProjectPanel extends qx.ui.container.Composite {
  /** Whether the libraries are visible */
  #opened = true;

  /** @type {qx.ui.container.Composite} */
  #content = new qx.ui.container.Composite(new qx.ui.layout.VBox());

  /** @type {qx.ui.basic.Label} */
  #hint = new qx.ui.basic.Label(this.tr("This project has no libraries.")).set({ textColor: "text-muted", padding: 8 });

  constructor() {
    super(new qx.ui.layout.VBox());
    const header = new qx.ui.container.Composite(new qx.ui.layout.HBox().set({ alignY: "middle" })).set({ appearance: "toolbar" });
    header.add(this.getQxObject("toggle"), { flex: 1 });
    header.add(this.getQxObject("collapse"));
    this.#content.add(this.#hint);
    this.#content.add(this.getQxObject("tree"));
    this.add(header);
    this.add(this.#content);
    this.getQxObject("tree").addListener("reveal", () => this.setOpened(true));
    this.setOpened(true);
  }

  /** @returns {qx.ui.form.Button} the name of the project */
  @qx.decorator.Object()
  toggle() {
    const button = new qx.ui.form.Button().set({ appearance: "toolbar-button", font: "bold" });
    button.addListener("execute", () => this.setOpened(!this.#opened));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  collapse() {
    const button = new qx.ui.form.Button(this.tr("Collapse all libraries and folders"), "@BootstrapIcons/arrows-collapse/16");
    button.set({ appearance: "toolbar-button", showFeatures: "icon", toolTipText: button.getLabel() });
    button.addListener("execute", () => this.getQxObject("tree").collapseAll());
    return button;
  }

  /** @returns {bibliograph.plugins.folders.Tree} */
  @qx.decorator.Object()
  tree() {
    return new bibliograph.plugins.folders.Tree();
  }

  /**
   * @param {string} name of the project
   * @param {bibliograph.plugins.folders.Tree.Content} content
   */
  showContent(name, content) {
    this.getQxObject("toggle").setLabel(name);
    const isEmpty = !content.libraries.length;
    this.#hint.setVisibility(isEmpty ? "visible" : "excluded");
    this.getQxObject("tree").setVisibility(isEmpty ? "excluded" : "visible");
    this.getQxObject("tree").showContent(content);
  }

  /**
   * Shows or hides the libraries
   *
   * @param {boolean} opened
   */
  setOpened(opened) {
    this.#opened = opened;
    const toggle = this.getQxObject("toggle");
    toggle.setIcon(`@BootstrapIcons/chevron-${opened ? "down" : "right"}/12`);
    toggle.getContentElement().setAttribute("aria-expanded", String(opened));
    this.getQxObject("collapse").setVisibility(opened ? "visible" : "hidden");
    this.#content.setVisibility(opened ? "visible" : "excluded");
  }
}
