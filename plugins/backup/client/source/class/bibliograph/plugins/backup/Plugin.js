/**
 * The client side: a window with the snapshots of the open library.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.backup.Plugin" })
class Plugin extends bibliograph.Plugin {
  /**
   * @returns {Array<{id: string, widget: qx.ui.menu.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.libraryMenu)
  buttons() {
    const command = this.context.command({
      label: this.tr("Backups"),
      icon: "@BootstrapIcons/clock-history/16",
      right: "manage",
      execute: () => this.showSnapshots()
    });
    this.button = new qx.ui.menu.Button(null, null, command);
    return [{ id: "backup", widget: this.button, order: 20 }];
  }

  /**
   * @param {{right: string|null}} state
   */
  @bibliograph.annotation.observe(bibliograph.api.state.right)
  showButton({ right }) {
    this.button.setVisibility(right === "manage" ? "visible" : "excluded");
  }

  /**
   * Shows the snapshots, until the user closes the window
   *
   * @returns {Promise<void>}
   */
  async showSnapshots() {
    const library = this.context.get(bibliograph.api.state.library);
    const { name } = this.context.get(bibliograph.api.state.libraries).find(({ id }) => id === library);
    // An error here, for example for the library of another system, is shown instead of the window
    const snapshots = await this.context.request("list_snapshots", { library }, { signal: this.context.signal });
    const view = new bibliograph.plugins.backup.Window({
      library: name,
      snapshots,
      dialogs: this.context.dialogs,
      load: () => this.context.request("list_snapshots", { library }),
      create: () => this.context.request("create_snapshot", { library }),
      restore: snapshot => this.context.request("restore_snapshot", { library, snapshot }),
      remove: snapshot => this.context.request("delete_snapshot", { library, snapshot })
    });
    const page = qx.core.Id.getQxObject("application/workspace/references");
    page.addOwnedQxObject(view, "backup");
    const stop = () => view.close();
    this.context.signal.addEventListener("abort", stop);
    try {
      await view.untilClosed();
    } finally {
      this.context.signal.removeEventListener("abort", stop);
      page.removeOwnedQxObject(view);
      view.destroy();
    }
  }
}
