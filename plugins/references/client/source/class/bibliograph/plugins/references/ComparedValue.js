/**
 * A value in a {@link bibliograph.plugins.references.ComparisonTable}, which the user can choose with a click. Names that are linked
 * with authority files are shown as in the form: the name of the entry, the printed one if it differs, and the authority files.
 *
 * Object IDs: `radio`, `text`
 *
 * @typedef {{prefix: string, label: string}} AuthorityFile how its identifiers begin, and its name
 * @typedef {{name: string, role?: Record<string, string>, entity?: string, pids?: string[]}} Name `entity` is the name that belongs to
 *   the identifiers
 */
@qx.define.Class({ events: { choose: "qx.event.type.Event" }, include: [qx.locale.MTranslation] })
class ComparedValue extends qx.ui.container.Composite {
  /**
   * @param {Name[]} names plain texts. Empty: there is no value
   * @param {string} label what it is the value of
   * @param {AuthorityFile[]} files
   */
  constructor(names, label, files) {
    super(new qx.ui.layout.HBox(8));
    this.set({ padding: [5, 8], margin: 3, cursor: "pointer" });
    this.isEmpty = !names.length;
    const shown = names.map(({ name }) => name).join("; ") || this.tr("(empty)").toString();
    this.getQxObject("radio").getContentElement().setAttribute("aria-label", `${label}: ${shown}`);
    this.getQxObject("text").setValue(this.isEmpty ? shown : this.#describe(names, files));
    this.add(this.getQxObject("radio"));
    this.add(this.getQxObject("text"), { flex: 1 });
    this.showChosen(false);
    this.addListener("tap", () => this.fireEvent("choose"));
  }

  /** @returns {qx.ui.form.RadioButton} */
  @qx.define.Object()
  radio() {
    const radio = new qx.ui.form.RadioButton().set({ alignY: "top", allowGrowY: false, marginTop: 2 });
    radio.addListener("execute", () => this.fireEvent("choose"));
    return radio;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  text() {
    return new qx.ui.basic.Label().set({ rich: true, wrap: true, cursor: "pointer" });
  }

  /**
   * @param {boolean} isChosen
   */
  showChosen(isChosen) {
    this.setBackgroundColor(isChosen ? "background-selected" : null);
    this.getQxObject("text").setTextColor(isChosen ? "text-selected" : this.isEmpty ? "text-muted" : null);
    this.getQxObject("radio").setValue(isChosen);
  }

  /**
   * @param {Name[]} names
   * @param {AuthorityFile[]} files
   * @returns {string} HTML. A line for each name if one of them is linked
   */
  #describe(names, files) {
    const { escape } = qx.bom.String;
    const { fileOf } = bibliograph.plugins.references.LinkedName;
    const isLinked = names.some(({ pids }) => pids?.length);
    const texts = names.map(({ name, role, entity, pids = [] }) => {
      const label = bibliograph.api.localize(role ?? {});
      const suffix = label ? ` (${escape(label)})` : "";
      if (!pids.length) {
        return escape(name) + suffix;
      }
      const known = entity || name;
      const tags = [...new Set(pids.map(pid => fileOf(pid, files)))].map(
        file => `<span style="border:1px solid; border-radius:9px; padding:0 6px; font-size:0.85em; white-space:nowrap">${escape(file)}</span>`
      );
      const printed = known === name ? "" : `<br>${escape(this.tr("printed: %1", name).toString())}`;
      return `<b>${escape(known)}</b>${suffix} ${tags.join(" ")}${printed}`;
    });
    return texts.join(isLinked ? "<br>" : "; ");
  }
}
