/**
 * The page "Duplicates" of the editor: the items that could describe the same publication as the one in the editor, grouped by
 * library. What does not count as a duplicate is folded below.
 *
 * Object IDs: `group-<number>` for each library, `line-<number>` for the lines that can be ticked, `message`, `different`, `count`,
 * `merge` with the `window` that it opens, `merged` with the result and `undo`,
 * and for what is folded `editions`, `linked` and `marked`, with `editions-<number>` etc. for their lines.
 *
 * @typedef {{state: string, library: string, library_name: string, key: string, label: string}} Target
 * @typedef {{item: Target, group: "probable"|"possible"|"other_edition"|"linked"|"different", reason: string, kind: string,
 *   can_edit: boolean, can_mark: boolean}} Duplicate
 * @typedef {{entries: Duplicate[], silent: string[], not_searched: string[], more: boolean}} Duplicates
 */
@qx.define.Class({
  events: {
    open: "qx.event.type.Data",

    /** The targets that the user wants to merge with the item in the editor */
    merge: "qx.event.type.Data",
    undo: "qx.event.type.Event",

    /** `{items, areDifferent}`: the user has decided about these items */
    mark: "qx.event.type.Data"
  },
  include: [qx.locale.MTranslation]
})
class DuplicatesPage extends qx.ui.container.Composite {
  /** What is folded, by the ID of the heading */
  static FOLDED = { editions: "other_edition", linked: "linked", marked: "different" };

  /** The server merges no more items at once, with that in the editor */
  static MAX_MERGED = 20;

  static KINDS = { doi: "DOI", isbn: "ISBN", pmid: "PMID", openalex: "OpenAlex" };

  #content = new qx.ui.container.Composite(new qx.ui.layout.VBox());
  #bar = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" })).set({ padding: [6, 10], decorator: "border-top" });

  /** @type {qx.ui.core.Widget[]} widgets with an object ID that are created again for each item */
  #shown = [];

  /** @type {Duplicates|null} */
  #duplicates = null;

  /** @type {Map<string, boolean>} what the user has ticked or not, by library and key. It stays when the list is loaded again */
  #ticks = new Map();

  /** @type {Set<string>} IDs of the headings that the user has opened. They stay open for the next items */
  #opened = new Set();

  /** @type {(library: string, name: string) => string} */
  #nameOf = (library, name) => name;

  #canMerge = false;

  /** @type {{label: string, show: () => unknown}|null} */
  #linkedPlace = null;

  constructor() {
    super(new qx.ui.layout.VBox());
    this.add(this.getQxObject("merged"));
    this.add(new qx.ui.container.Scroll(this.#content), { flex: 1 });
    this.#bar.add(this.getQxObject("merge"));
    this.#bar.add(this.getQxObject("different"));
    this.#bar.add(new qx.ui.core.Spacer(), { flex: 1 });
    this.#bar.add(this.getQxObject("count"));
    this.#bar.exclude();
    this.add(this.#bar);
  }

  /** @returns {bibliograph.plugins.duplicates.MergeResult} */
  @qx.define.Object()
  merged() {
    const result = new bibliograph.plugins.duplicates.MergeResult();
    result.addListener("undo", () => this.fireEvent("undo"));
    return result;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  merge() {
    const button = new qx.ui.form.Button(this.tr("Compare and merge …"), "@BootstrapIcons/intersect/14").set({ appearance: "primary-button" });
    button.addListener("execute", () => this.fireDataEvent("merge", this.#ticked().map(({ item }) => item)));
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  different() {
    const button = new qx.ui.form.Button(this.tr("Not the same"));
    button.addListener("execute", () => this.fireDataEvent("mark", { items: this.#ticked().map(({ item }) => item), areDifferent: true }));
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  count() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", alignY: "middle" });
  }

  /**
   * @param {Duplicates} duplicates
   * @param {object} options
   * @param {(library: string, name: string) => string} options.nameOf the name of a library that tells it from all others
   * @param {{label: string, show: () => unknown}|null} options.linkedPlace where users see how the linked items are connected
   * @param {boolean} options.canMerge whether the user can change the item in the editor
   */
  showDuplicates(duplicates, { nameOf, linkedPlace, canMerge }) {
    this.#canMerge = canMerge;
    this.#duplicates = duplicates;
    this.#nameOf = nameOf;
    this.#linkedPlace = linkedPlace;
    this.#render();
  }

  /**
   * Shows a text instead of a list.
   *
   * @param {string} text
   */
  showMessage(text) {
    this.clear();
    this.#addMessage([text]);
  }

  /** Removes what is shown, and what the user has ticked */
  clear() {
    this.#duplicates = null;
    this.#ticks.clear();
    this.#empty();
    this.#bar.exclude();
    this.getQxObject("merged").exclude();
  }

  #empty() {
    this.#shown.forEach(widget => this.removeOwnedQxObject(widget));
    this.#shown = [];
    this.#content.removeAll().forEach(widget => widget.destroy());
  }

  /** @returns {Duplicate[]} those that count as duplicates */
  #candidates() {
    return (this.#duplicates?.entries ?? []).filter(({ group }) => group === "probable" || group === "possible");
  }

  /**
   * @param {Duplicate} duplicate
   * @returns {boolean}
   */
  #isTicked({ item, group }) {
    return this.#ticks.get(`${item.library}/${item.key}`) ?? group === "probable";
  }

  /** @returns {Duplicate[]} */
  #ticked() {
    return this.#candidates().filter(each => this.#isTicked(each));
  }

  #render() {
    this.#empty();
    const { entries, silent, not_searched: notSearched, more } = this.#duplicates;
    const candidates = this.#candidates();
    const libraries = [...new Set(candidates.map(({ item }) => item.library))];
    let number = 0;
    libraries.forEach((library, index) => {
      const same = candidates.filter(({ item }) => item.library === library);
      const group = new bibliograph.plugins.duplicates.DuplicateGroup();
      const isLocked = !same[0].can_edit;
      group.showLibrary(this.#nameOf(library, same[0].item.library_name), isLocked ? this.tr("You cannot change this library") : "", isLocked);
      this.#show(group, `group-${index}`);
      for (const duplicate of same) {
        const { item } = duplicate;
        const line = this.#line(duplicate, { note: this.#reason(duplicate), isTicked: this.#isTicked(duplicate) });
        line.addListener("tick", event => {
          this.#ticks.set(`${item.library}/${item.key}`, event.getData());
          this.#updateButtons();
        });
        this.#name(line, `line-${number++}`);
        group.addLine(line);
      }
    });
    for (const [id, name] of Object.entries(bibliograph.plugins.duplicates.DuplicatesPage.FOLDED)) {
      const same = entries.filter(({ group }) => group === name);
      if (same.length) {
        this.#showFolded(id, same);
      }
    }
    this.#addMessage([
      !candidates.length && this.tr("No duplicates were found."),
      more && this.tr("There are more. Only the first ones are shown."),
      silent.length && this.tr("These libraries do not answer: %1", silent.join(", ")),
      notSearched.length && this.tr("Not searched, because there is no copy of them in Bibliograph: %1", notSearched.join(", "))
    ]);
    this.#bar.setVisibility(candidates.length ? "visible" : "excluded");
    this.#updateButtons();
  }

  /**
   * @param {"editions"|"linked"|"marked"} id
   * @param {Duplicate[]} entries
   */
  #showFolded(id, entries) {
    const label = {
      editions: this.tr("Other editions (%1)", entries.length),
      linked: this.tr("Already linked (%1)", entries.length),
      marked: this.tr("Marked as not the same (%1)", entries.length)
    }[id];
    const isOpen = this.#opened.has(id);
    const group = new bibliograph.plugins.duplicates.DuplicateGroup();
    group.showFolded(label, isOpen, id === "linked" ? this.#linkedPlace : null);
    group.addListener("toggle", event => {
      this.#opened[event.getData() ? "add" : "delete"](id);
      this.#render();
    });
    this.#show(group, id);
    if (!isOpen) {
      return;
    }
    entries.forEach((duplicate, index) => {
      const { item, can_mark: canMark } = duplicate;
      const action = id === "marked" && canMark ? this.tr("Take back").toString() : "";
      const line = this.#line(duplicate, { note: this.#nameOf(item.library, item.library_name), action });
      line.addListener("action", () => this.fireDataEvent("mark", { items: [item], areDifferent: false }));
      this.#name(line, `${id}-${index}`);
      group.addLine(line);
    });
  }

  /**
   * @param {Duplicate} duplicate
   * @param {{note: string, isTicked?: boolean, action?: string}} options see {@link bibliograph.plugins.duplicates.DuplicateLine}
   * @returns {bibliograph.plugins.duplicates.DuplicateLine}
   */
  #line({ item }, { note, isTicked, action }) {
    const line = new bibliograph.plugins.duplicates.DuplicateLine({ label: item.label || item.key, note, isTicked, action });
    line.addListener("open", () => this.fireDataEvent("open", item));
    return line;
  }

  /**
   * @param {Duplicate} duplicate
   * @returns {string}
   */
  #reason({ reason, kind }) {
    const name = bibliograph.plugins.duplicates.DuplicatesPage.KINDS[kind] ?? kind;
    switch (reason) {
      case "identifier":
        return this.tr("Same %1", name);
      case "title":
        return this.tr("Same title, author and year");
      case "other_title":
        return this.tr("Possible: same %1, but not the same title", name);
      case "other_identifier":
        return this.tr("Possible: other %1", name);
      case "no_year":
        return this.tr("Possible: the year is missing");
      case "other_place":
        return this.tr("Possible: not the same journal or book");
      case "almost_same_title":
        return this.tr("Possible: almost the same title");
      default:
        return "";
    }
  }

  /** The buttons are for the ticked items */
  #updateButtons() {
    const ticked = this.#ticked();
    const canMark = ticked.every(each => each.can_mark);
    const { MAX_MERGED } = bibliograph.plugins.duplicates.DuplicatesPage;
    this.getQxObject("merge").set({
      enabled: ticked.length > 0 && ticked.length < MAX_MERGED && this.#canMerge,
      toolTipText:
        !this.#canMerge ? this.tr("You cannot change this library") :
        ticked.length < MAX_MERGED ? null :
        this.tr("At most %1 items can be merged at once", MAX_MERGED)
    });
    this.getQxObject("different").set({
      enabled: ticked.length > 0 && canMark,
      toolTipText: canMark ? this.tr("Do not suggest the selected items here any more") : this.tr("You can change neither of the two libraries")
    });
    this.getQxObject("count").setValue(this.tr("%1 selected", ticked.length));
  }

  /**
   * @param {Array<string|false>} texts
   */
  #addMessage(texts) {
    const shown = texts.filter(Boolean);
    if (shown.length) {
      const html = shown.map(each => qx.bom.String.escape(each.toString())).join("<br>");
      this.#show(new qx.ui.basic.Label(html).set({ rich: true, textColor: "text-muted", padding: 10 }), "message");
    }
  }

  /**
   * @param {qx.ui.core.Widget} widget
   * @param {string} id
   */
  #show(widget, id) {
    this.#name(widget, id);
    this.#content.add(widget);
  }

  /**
   * @param {qx.ui.core.Widget} widget one that exists only until the list changes
   * @param {string} id
   */
  #name(widget, id) {
    this.addOwnedQxObject(widget, id);
    this.#shown.push(widget);
  }
}
