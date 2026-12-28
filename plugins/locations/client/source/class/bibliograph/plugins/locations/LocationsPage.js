/**
 * The page "Locations" of the editor: the folders that contain the item, and those of the same item in other libraries.
 *
 * Object IDs: `group-<number>` for each item, which begins with the one in the editor, `line-<number>` for all lines, `outside`,
 * and `message`.
 *
 * @typedef {{state: "known"|"trashed"|"missing", library: string, library_name: string, key: string, label: string}} Target
 * @typedef {{item: Target, folders: Array<Array<{key: string, name: string}>>, link: "own"|"outgoing"|"incoming"|"through",
 *   through: string}} Location
 * @typedef {{entries: Location[], outside: string[], silent: string[], more: boolean}} Locations
 * @typedef {{library: string, key: string, query: {folder?: string, trashed?: boolean}}} Place an item, and what the table has to
 *   show there
 */
@qx.decorator.Class({ events: { open: "qx.event.type.Data" }, include: [qx.locale.MTranslation] })
class LocationsPage extends qx.ui.container.Scroll {
  #content = new qx.ui.container.Composite(new qx.ui.layout.VBox());

  /** @type {qx.ui.core.Widget[]} widgets with an object ID that are created again for each item */
  #shown = [];

  /** @type {Array<{line: bibliograph.plugins.locations.LocationLine, place: Place}>} */
  #lines = [];

  /** What the table shows */
  #current = { library: null, query: {} };

  constructor() {
    super();
    this.add(this.#content);
  }

  /**
   * @param {Locations} locations
   * @param {(library: string, name: string) => string} nameOf the name of a library that tells it from all others
   */
  showLocations({ entries, outside, silent, more }, nameOf) {
    this.clear();
    const own = entries[0].item;
    entries.forEach(({ item, folders, link, through }, index) => {
      const isAlone = entries.filter(each => each.item.library === item.library).length === 1;
      const isOwn = link === "own";
      const group = new bibliograph.plugins.locations.LocationGroup({
        name: nameOf(item.library, item.library_name),
        // Several copies in a library, and other titles, have to be told from each other
        about: item.label !== own.label || !isAlone ? item.label : "",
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
      silent.length && this.tr("These libraries do not answer: %1", silent.join(", "))
    ].filter(Boolean);
    if (messages.length) {
      const text = messages.map(each => qx.bom.String.escape(each.toString())).join("<br>");
      this.#show(new qx.ui.basic.Label(text).set({ rich: true, textColor: "text-muted", padding: 10 }), "message");
    }
    this.#mark();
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

  /** Removes what is shown */
  clear() {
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
