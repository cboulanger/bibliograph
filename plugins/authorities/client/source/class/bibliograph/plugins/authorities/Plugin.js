/**
 * The client side: a window in which users link a name with the entries that it stands for.
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** Stands for the entries of the library itself, see `server/__init__.py` */
  static OWN = { id: "library", prefix: "urn:uuid:" };

  /**
   * The editor of `references` shows a button beside each name because of this
   *
   * @returns {Array<{id: string, edit: Function, files: Function}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.names)
  names() {
    return [{ id: "authorities", edit: options => this.edit(options), files: () => this.files() }];
  }

  /**
   * The authority files that can be asked, and the entries of the library itself
   *
   * @returns {Promise<Array<{id: string, label: string, prefix: string, kinds?: string[]}>>}
   */
  async files() {
    const files = await this.context.request("list_sources", {}, { signal: this.context.signal });
    const { id, prefix } = Plugin.OWN;
    return [...files, { id, prefix, label: this.tr("This library") }];
  }

  /**
   * Lets the user edit the links of a name
   *
   * @param {{printed: string[], kind: string, pids: string[], editable: boolean, isSingle?: boolean}} options
   * @returns {Promise<{printed: string[], pids: string[], name: string}|null>}
   */
  async edit({ printed, kind, pids, editable, isSingle = false }) {
    const { actions } = bibliograph.plugins.references.api;
    const library = this.context.get(bibliograph.api.state.library);
    const files = await this.files();
    const links = new bibliograph.plugins.authorities.LinksWindow({
      printed,
      pids,
      editable,
      isSingle,
      sources: files.filter(({ kinds }) => !kinds || kinds.includes(kind)),
      fileOf: pid => files.find(({ prefix }) => (pid ?? Plugin.OWN.prefix).startsWith(prefix))?.label ?? "",
      dialogs: this.context.dialogs,
      find: (source, text) => this.context.request("search", { library, source, kind, text }),
      describe: pid => this.context.request("describe_entry", { library, pid, kind }),
      create: name => this.context.request("add_entity", { library, body: { kind, name } }),
      rename: (pid, name) => this.context.request("rename", { library, body: { pid, kind, name } }),
      showItems: linked => this.context.call(actions.show, { pids: linked })
    });
    const page = qx.core.Id.getQxObject("application/workspace/references");
    page.addOwnedQxObject(links, "authorities");
    this.context.dialogs.place(links); // The editor can be in a browser window
    const stop = () => links.close();
    this.context.signal.addEventListener("abort", stop);
    try {
      return await links.ask();
    } finally {
      this.context.signal.removeEventListener("abort", stop);
      page.removeOwnedQxObject(links);
      links.destroy();
    }
  }
}
