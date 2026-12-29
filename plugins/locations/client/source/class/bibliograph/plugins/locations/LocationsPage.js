/**
 * The page "Locations" of the editor: the folders that contain the item, and those of the same item in other libraries.
 *
 * Object IDs: `group-<number>` for each item, which begins with the one in the editor, `line-<number>` for all lines, `outside`,
 * `message`, `left` with the fields that stay different and `again` to compare them, `updated` with the result of an update, and at the
 * bottom `update` with the `window` that it opens, `count`, and `locked`.
 *
 * @typedef {{state: "known"|"trashed"|"missing", library: string, library_name: string, key: string, label: string}} Target
 * @typedef {{item: Target, folders: Array<Array<{key: string, name: string}>>, link: "own"|"outgoing"|"incoming"|"through",
 *   through: string, state: {outdated: Field[], differs: Field[]}|null}} Location
 * @typedef {{name: string, labels: Record<string, string>}} Field
 * @typedef {{fields: number, suggested: number, can_update: boolean, left: Field[], can_leave: boolean}} Difference
 * @typedef {{entries: Location[], outside: string[], silent: string[], more: boolean,
 *   difference: Difference|null}} Locations
 * @typedef {{library: string, key: string, query: {folder?: string, trashed?: boolean}}} Place an item, and what the table has to
 *   show there
 */
@qx.define.Class({
  events: {
    open: "qx.event.type.Data",

    /** The user wants to compare the copies */
    update: "qx.event.type.Event",
    undo: "qx.event.type.Event",

    /** The user wants to compare fields again that were left different */
    again: "qx.event.type.Event"
  },
  include: [qx.locale.MTranslation]
})
class LocationsPage extends qx.ui.container.Composite {
  #content = new qx.ui.container.Composite(new qx.ui.layout.VBox());
  #bar = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" })).set({ padding: [6, 10], decorator: "border-top" });

  /** @type {qx.ui.core.Widget[]} widgets with an object ID that are created again for each item */
  #shown = [];

  /** @type {Array<{line: bibliograph.plugins.locations.LocationLine, place: Place}>} */
  #lines = [];

  /** What the table shows */
  #current = { library: null, query: {} };

  constructor() {
    super(new qx.ui.layout.VBox());
    this.add(this.getQxObject("updated"));
    this.add(new qx.ui.container.Scroll(this.#content), { flex: 1 });
    this.#bar.add(this.getQxObject("update"));
    this.#bar.add(this.getQxObject("count"));
    this.#bar.add(this.getQxObject("locked"), { flex: 1 });
    this.#bar.exclude();
    this.add(this.#bar);
  }

  /** @returns {bibliograph.plugins.references.ResultLine} */
  @qx.define.Object()
  updated() {
    const result = new bibliograph.plugins.references.ResultLine();
    result.addListener("undo", () => this.fireEvent("undo"));
    return result;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  update() {
    const button = new qx.ui.form.Button(this.tr("Compare and update …"), "@BootstrapIcons/arrow-repeat/14").set({ appearance: "primary-button" });
    button.addListener("execute", () => this.fireEvent("update"));
    return button;
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  count() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", alignY: "middle" });
  }

  /** @returns {qx.ui.basic.Atom} */
  @qx.define.Object()
  locked() {
    return new qx.ui.basic.Atom(null, "@BootstrapIcons/lock/14").set({ textColor: "text-muted", alignY: "middle", allowShrinkX: true });
  }

  /**
   * @param {Locations} locations
   * @param {(library: string, name: string) => string} nameOf the name of a library that tells it from all others
   */
  showLocations({ entries, outside, silent, more, difference }, nameOf) {
    this.#empty();
    const own = entries[0].item;
    entries.forEach(({ item, folders, link, through, state }, index) => {
      const isAlone = entries.filter(each => each.item.library === item.library).length === 1;
      const isOwn = link === "own";
      const group = new bibliograph.plugins.locations.LocationGroup({
        name: nameOf(item.library, item.library_name),
        // Several copies in a library, and other titles, have to be told from each other
        about: item.label !== own.label || !isAlone ? item.label : "",
        state: this.#describeState(state, difference),
        relation: this.#relation(link, through),
        acronym: isOwn ? "" : "OWL",
        message: item.state === "missing" ? this.tr("This item was deleted.") : ""
      });
      this.#show(group, `group-${index}`);
      const place = query => ({ library: item.library, key: item.key, query });
      if (item.state === "missing") {
        group.addListener("open", () => this.fireDataEvent("open", { library: item.library, key: null, query: {} }));
        return;
      }
      const isTrashed = item.state === "trashed";
      group.addListener("open", () => this.fireDataEvent("open", place(isTrashed ? { trashed: true } : {})));
      if (isTrashed) {
        this.#addLine(group, place({ trashed: true }), "trash", [this.tr("Trash").toString()]);
      } else if (!folders.length) {
        this.#addLine(group, place({}), "collection", [this.tr("All items").toString()], this.tr("Not in a folder").toString());
      }
      for (const path of folders) {
        this.#addLine(group, place({ folder: path.at(-1).key }), "folder", path.map(({ name }) => name));
      }
    });
    if (outside.length) {
      this.#showOutside(outside);
    }
    const messages = [
      more && this.tr("There are more. Only the first ones are shown."),
      silent.length && this.tr("These libraries do not answer, so their copies are missing here and were not compared: %1", silent.join(", "))
    ].filter(Boolean);
    if (messages.length) {
      const text = messages.map(each => qx.bom.String.escape(each.toString())).join("<br>");
      this.#show(new qx.ui.basic.Label(text).set({ rich: true, textColor: "text-muted", padding: 10 }), "message");
    }
    if (difference?.left.length) {
      this.#showLeft(difference);
    }
    this.#showBar(entries, difference, nameOf);
    this.#mark();
  }

  /**
   * @param {{outdated: Field[], differs: Field[]}|null} state
   * @param {Difference|null} difference
   * @returns {{text: string, isCurrent: boolean}|null}
   */
  #describeState(state, difference) {
    if (!state || !difference) {
      return null;
    }
    const { outdated, differs } = state;
    const texts = [
      outdated.length && this.tr("Outdated: %1", this.#namesOf(outdated)),
      differs.length && this.tr("Differs: %1", this.#namesOf(differs))
    ].filter(Boolean);
    const isCurrent = !texts.length;
    const current = difference.fields ? this.tr("Newest") : this.tr("Up to date");
    return { text: isCurrent ? current.toString() : texts.join(" · "), isCurrent };
  }

  /**
   * @param {Field[]} fields
   * @returns {string}
   */
  #namesOf(fields) {
    const known = { type: this.tr("Type"), creators: this.tr("Persons") };
    return fields.map(({ name, labels }) => known[name] ?? bibliograph.api.localize(labels)).join(", ");
  }

  /**
   * @param {Difference} difference
   */
  #showLeft({ left, can_leave: canCompare }) {
    const line = new qx.ui.container.Composite(new qx.ui.layout.HBox(8)).set({ padding: [8, 10], decorator: "border-bottom" });
    const text = qx.bom.String.escape(this.tr("Left different: %1", this.#namesOf(left)).toString());
    line.add(new qx.ui.basic.Label(text).set({ rich: true, wrap: true, textColor: "text-muted" }), { flex: 1 });
    if (canCompare) {
      const again = new bibliograph.plugins.locations.TextLink(this.tr("Compare again"));
      again.addListener("execute", () => this.fireEvent("again"));
      line.addOwnedQxObject(again, "again");
      line.add(again);
    }
    this.#show(line, "left");
  }

  /**
   * @param {Location[]} entries
   * @param {Difference|null} difference
   * @param {(library: string, name: string) => string} nameOf
   */
  #showBar(entries, difference, nameOf) {
    if (!difference?.fields) {
      this.#bar.exclude();
      return;
    }
    const { fields, suggested, can_update: canUpdate } = difference;
    const open = fields - suggested;
    const details = [
      suggested && this.tr("%1 with a suggestion", suggested),
      open && this.trn("1 needs your choice", "%1 need your choice", open, open)
    ];
    const names = entries.filter(({ state }) => state?.outdated.length || state?.differs.length).map(({ item }) => nameOf(item.library, item.library_name));
    this.getQxObject("count").setValue(`${this.trn("1 field differs", "%1 fields differ", fields, fields)}: ${details.filter(Boolean).join(", ")}.`);
    this.getQxObject("locked").setLabel(this.tr("These copies stay as they are, because you cannot change their libraries: %1", names.join(", ")));
    ["update", "count"].forEach(id => this.getQxObject(id).setVisibility(canUpdate ? "visible" : "excluded"));
    this.getQxObject("locked").setVisibility(canUpdate ? "excluded" : "visible");
    this.#bar.show();
  }

  /**
   * Highlights the line of the place that is open.
   *
   * @param {string|null} library
   * @param {Record<string, unknown>} query what the table shows, see the state of `references`
   */
  setCurrent(library, query) {
    this.#current = { library, query };
    this.#mark();
  }

  /** Removes what is shown, also the result of the last update */
  clear() {
    this.#empty();
    this.#bar.exclude();
    this.getQxObject("updated").exclude();
  }

  #empty() {
    this.#shown.forEach(widget => this.removeOwnedQxObject(widget));
    this.#shown = [];
    this.#lines = [];
    this.#content.removeAll().forEach(widget => widget.destroy());
  }

  /** Follows the place that is open */
  #mark() {
    const { library, query } = this.#current;
    for (const { line, place } of this.#lines) {
      const isSame = JSON.stringify(place.query) === JSON.stringify(query);
      line.setCurrent(isSame && place.library === library, this.tr("Open now").toString());
    }
  }

  /**
   * @param {"own"|"outgoing"|"incoming"|"through"} link
   * @param {string} through
   * @returns {string}
   */
  #relation(link, through) {
    switch (link) {
      case "own":
        return this.tr("This library");
      case "outgoing":
        return this.tr("is the same as");
      case "incoming":
        return this.tr("is the same as, linked from there");
      default:
        return this.tr("is the same as, through “%1”", through);
    }
  }

  /**
   * @param {bibliograph.plugins.locations.LocationGroup} group
   * @param {Place} place
   * @param {string} icon
   * @param {string[]} path
   * @param {string} [hint]
   */
  #addLine(group, place, icon, path, hint) {
    const line = new bibliograph.plugins.locations.LocationLine({ icon: `@BootstrapIcons/${icon}/14`, path, hint });
    line.addListener("open", () => this.fireDataEvent("open", place));
    this.#name(line, `line-${this.#lines.length}`);
    this.#lines.push({ line, place });
    group.add(line);
  }

  /**
   * @param {string[]} addresses
   */
  #showOutside(addresses) {
    const group = new bibliograph.plugins.locations.LocationGroup({
      name: this.tr("Outside of Bibliograph"),
      isLibrary: false,
      relation: this.tr("is the same as"),
      acronym: "OWL"
    });
    this.#show(group, "outside");
    for (const address of addresses) {
      const line = new bibliograph.plugins.locations.LocationLine({ icon: "@BootstrapIcons/box-arrow-up-right/14", path: [address] });
      line.addListener("open", () => window.open(address, "_blank", "noopener"));
      group.add(line);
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
   * @param {qx.ui.core.Widget} widget one that exists only for the present item
   * @param {string} id
   */
  #name(widget, id) {
    this.addOwnedQxObject(widget, id);
    this.#shown.push(widget);
  }
}
