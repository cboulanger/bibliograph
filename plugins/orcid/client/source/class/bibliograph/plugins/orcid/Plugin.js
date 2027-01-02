/**
 * The client side: a tab in the settings of the user, for the own ORCID iD. Without a registration at ORCID, it is hidden.
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** @type {bibliograph.Visit|null} while the user is at ORCID */
  #visit = null;

  /**
   * @returns {Array<{id: string, label: string, widget: qx.ui.core.Widget, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.preferences.api.points.sections)
  section() {
    this.form = new bibliograph.plugins.orcid.AccountForm({
      load: () => this.context.request("account"),
      connect: () => this.#visitOrcid(),
      disconnect: async () => {
        const question = this.tr("Disconnect the ORCID iD? Bibliograph then no longer knows that it is yours.");
        if (await this.context.dialogs.confirm(question)) {
          await this.context.request("disconnect");
        }
      }
    });
    this.context.onStop(() => this.form.stopWaiting());
    const widget = this.form.getWidget();
    widget.addOwnedQxObject(this.form, "form");
    return [{ id: "orcid", label: "ORCID", widget, order: 20 }];
  }

  /**
   * ORCID has answered, something else has changed, or events may have been missed without a connection
   *
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  @bibliograph.annotation.on(bibliograph.plugins.orcid.api.events.changed)
  @bibliograph.annotation.on(bibliograph.api.events.connected)
  async update() {
    if (!this.context.isVisitor) {
      await Promise.all([this.#visit?.check(), this.form.load()]);
    }
  }

  /**
   * Opens ORCID in another window
   *
   * @returns {bibliograph.Visit}
   */
  #visitOrcid() {
    const visit = new bibliograph.Visit({
      begin: () => this.context.request("begin_visit"),
      load: id => this.context.request("visit_progress", { visit: id }),
      cancel: id => this.context.request("cancel_visit", { visit: id })
    });
    this.#visit = visit;
    visit.getAnswer().then(() => {
      if (this.#visit === visit) {
        this.#visit = null;
      }
    });
    return visit;
  }
}
