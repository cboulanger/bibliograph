/**
 * The client side: a window in which users find the entry that a name stands for.
 */
@qx.decorator.Class({ name: "bibliograph.plugins.authorities.Plugin" })
class Plugin extends bibliograph.Plugin {
  /** Stands for the entries of the library itself, see `server/__init__.py` */
  static OWN = "library";

  /**
   * The editor of `references` shows a button beside each name because of this
   *
   * @returns {Array<{id: string, choose: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.names)
  names() {
    return [{ id: "authorities", choose: options => this.choose(options) }];
  }

  /**
   * Lets the user choose an entry
   *
   * @param {{text: string, kind: string, pid: string|null}} options
   * @returns {Promise<{pid: string, name: string}|null>}
   */
  async choose({ text, kind, pid }) {
    const { actions } = bibliograph.plugins.references.api;
    const library = this.context.get(bibliograph.api.state.library);
    const files = await this.context.request("list_sources", {}, { signal: this.context.signal });
    const sources = [
      ...files.filter(({ kinds }) => kinds.includes(kind)),
      { id: Plugin.OWN, label: this.tr("This library") }
    ];
    const chooser = new bibliograph.plugins.authorities.Chooser({
      text,
      pid,
      sources,
      dialogs: this.context.dialogs,
      find: (source, wanted) => this.context.request("search", { library, source, kind, text: wanted }),
      create: name => this.context.request("add_entity", { library, body: { kind, name } }),
      rename: (entry, name) => this.context.request("rename", { library, body: { pid: entry, kind, name } }),
      showItems: entry => this.context.call(actions.show, { pid: entry })
    });
    const page = qx.core.Id.getQxObject("application/workspace/references");
    page.addOwnedQxObject(chooser, "authorities");
    const stop = () => chooser.close();
    this.context.signal.addEventListener("abort", stop);
    try {
      return await chooser.ask();
    } finally {
      this.context.signal.removeEventListener("abort", stop);
      page.removeOwnedQxObject(chooser);
      chooser.destroy();
    }
  }
}
