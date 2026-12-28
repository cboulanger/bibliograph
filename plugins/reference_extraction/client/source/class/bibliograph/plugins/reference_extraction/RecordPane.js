/**
 * What databases know about the selected reference: the record that it has its data from, or records that the user can choose from.
 *
 * Object IDs: `status`, `undo`, `none` and `again`, and for each suggestion `suggestion-0`, `suggestion-1` …, each with the part
 * `choose`.
 *
 * @typedef {{address: string, page: string, database: string, creators: string, title: string, date: string, details: string,
 *   is_other_edition: boolean}} Suggestion
 */
@qx.decorator.Class({
  events: {
    /** The address of the record that describes the reference, or an empty text if none of them does */
    choose: "qx.event.type.Data",
    undo: "qx.event.type.Event",
    searchAgain: "qx.event.type.Event"
  },
  include: [qx.locale.MTranslation]
})
class RecordPane extends qx.ui.container.Composite {
  #suggestions = new qx.ui.container.Composite(new qx.ui.layout.VBox(10));

  /** @type {qx.ui.core.Widget[]} */
  #shown = [];

  #isEditable = false;

  constructor() {
    super(new qx.ui.layout.VBox(6));
    this.add(new qx.ui.basic.Label(this.tr("Record in a database")).set({ font: "bold", marginTop: 8 }));
    this.add(this.getQxObject("status"));
    this.add(this.#suggestions);
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.Flow(6, 6));
    ["undo", "none", "again"].forEach(id => buttons.add(this.getQxObject(id)));
    this.add(buttons);
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.decorator.Object()
  status() {
    return new qx.ui.basic.Label().set({ rich: true, selectable: true });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  undo() {
    const button = new qx.ui.form.Button(this.tr("Undo the match"));
    button.setToolTipText(this.tr("The reference gets the data from the PDF again, for all who cite this publication."));
    button.addListener("execute", () => this.fireEvent("undo"));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  none() {
    const button = new qx.ui.form.Button(this.tr("None of these"));
    button.addListener("execute", () => this.fireDataEvent("choose", ""));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  again() {
    const button = new qx.ui.form.Button(this.tr("Search again"));
    button.addListener("execute", () => this.fireEvent("searchAgain"));
    return button;
  }

  /**
   * @param {bibliograph.plugins.citation_links.CitationsPage.Reference} reference
   * @param {boolean} isEditable whether the user can change the item
   * @param {boolean} hasDatabases whether there is a database to ask
   */
  showReference({ record, database, record_page: page }, isEditable, hasDatabases) {
    this.#isEditable = isEditable;
    this.showSuggestions([]);
    const { escape } = qx.bom.String;
    const texts = {
      found: this.tr("The data is from: %1", RecordPane.#link(page, database)),
      suggested: this.tr("These records could be the publication:"),
      missing: this.tr("No database has a record of this publication."),
      unsearchable: this.tr("A search needs an identifier, or title and author.")
    };
    const text = record ? texts[record] : this.tr("Not all databases were asked yet.");
    this.getQxObject("status").setValue(record === "found" ? String(text) : escape(String(text)));
    const show = (id, isVisible) => this.getQxObject(id).setVisibility(isVisible && isEditable ? "visible" : "excluded");
    show("undo", record === "found");
    show("none", record === "suggested");
    show("again", hasDatabases && !["found", "unsearchable"].includes(record));
    this.getQxObject("again").setLabel(record ? this.tr("Search again") : this.tr("Find record"));
    this.setVisibility(record || hasDatabases ? "visible" : "excluded");
  }

  /**
   * @param {Suggestion[]} suggestions
   */
  showSuggestions(suggestions) {
    this.#shown.forEach(widget => {
      this.removeOwnedQxObject(widget);
      widget.destroy();
    });
    this.#shown = suggestions.map((suggestion, index) => {
      const widget = this.#createSuggestion(suggestion);
      this.addOwnedQxObject(widget, `suggestion-${index}`);
      this.#suggestions.add(widget);
      return widget;
    });
  }

  /**
   * @param {Suggestion} suggestion
   * @returns {qx.ui.container.Composite}
   */
  #createSuggestion({ address, page, database, creators, title, date, details, is_other_edition: isOtherEdition }) {
    const { escape } = qx.bom.String;
    const box = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    const lines = [
      escape(`${[creators, date && `(${date})`].filter(Boolean).join(" ")}: ${title}`),
      escape(details),
      isOtherEdition && escape(String(this.tr("The year is another one, so this can be another edition."))),
      RecordPane.#link(page, database)
    ];
    box.add(new qx.ui.basic.Label(lines.filter(Boolean).join("<br>")).set({ rich: true, selectable: true }));
    const choose = new qx.ui.form.Button(this.tr("This is it")).set({
      allowGrowX: false,
      visibility: this.#isEditable ? "visible" : "excluded"
    });
    choose.addListener("execute", () => this.fireDataEvent("choose", address));
    box.addOwnedQxObject(choose, "choose");
    box.add(choose);
    return box;
  }

  /**
   * @param {string} address comes from a database, so nothing but web addresses may be opened
   * @param {string} text
   * @returns {string} HTML
   */
  static #link(address, text) {
    const { escape } = qx.bom.String;
    return /^https?:\/\//.test(address) ?
      `<a href="${escape(address)}" target="_blank" rel="noopener noreferrer" style="color: inherit">${escape(text)}</a>` :
      escape(text);
  }
}
