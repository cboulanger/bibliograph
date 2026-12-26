/**
 * A window in which users add a relation or edit one.
 *
 * Object IDs below `application/workspace/references/relation`: `predicate`, `address` (another predicate), `kind` (what the
 * item is related to), `from`, `until`, `message`, `cancel` and `save`. For items: `library`, `search`, `find` and `found`, the
 * list. For authority files: `entry-kind`, `entries` and `entry`. Otherwise: `iri`, or `text` and `language`.
 *
 * @typedef {bibliograph.plugins.references.Statements.Statement} Statement
 * @typedef {{library: string, key: string, label: string}} Choice
 */
@qx.decorator.Class()
class RelationWindow extends bibliograph.Window {
  #options;

  /** @type {PromiseWithResolvers<Statement[]|null>} */
  #answer = Promise.withResolvers();

  /** @type {Record<string, qx.ui.container.Composite>} the fields for each kind of object */
  #panes = {};

  /** @type {{pid: string, name: string}|null} the chosen entry of an authority file */
  #entry = null;

  /** Counts the searches, because an older one can end later */
  #searches = 0;

  /**
   * @param {object} options
   * @param {Statement|null} options.statement the relation to edit, or null for a new one
   * @param {string} options.name what is known about its object
   * @param {Choice[]} options.items for new relations, items that are already chosen
   * @param {string} options.item key of the item that the relation belongs to
   * @param {string} options.library ID of its library
   * @param {Array<{id: string, name: string}>} options.libraries where items can be searched
   * @param {bibliograph.plugins.relations.Vocabulary} options.vocabulary
   * @param {(library: string, text: string) => Promise<Choice[]>} options.find
   * @param {((kind: string) => Promise<{pids: string[], name: string}|null>)|null} options.findEntry lets the user choose an
   *   entry of an authority file, null if no plugin offers this
   */
  constructor(options) {
    super(options.statement ? qx.locale.Manager.tr("Edit relation") : qx.locale.Manager.tr("Add relation"));
    this.#options = options;
    this.set({ layout: new qx.ui.layout.VBox(10), modal: true, showMinimize: false, width: 560, height: 520, contentPadding: 12 });
    this.#addPredicate();
    this.#addObject();
    this.#addPeriod();
    this.add(this.getQxObject("message"));
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(5, "right"));
    buttons.add(this.getQxObject("cancel"));
    buttons.add(this.getQxObject("save"));
    this.add(buttons);
    this.#fill();

    this.addListener("appear", () => this.center());
    this.addListener("close", () => this.#answer.resolve(null));
    this.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Escape") {
        this.close();
      }
    });
  }

  /**
   * Opens the window.
   *
   * @returns {Promise<Statement[]|null>} the relations, several only if several items were chosen before. Null if the user
   *   closes the window without saving
   */
  ask() {
    this.open();
    this.getQxObject("predicate").focus();
    return this.#answer.promise;
  }

  // Parts

  /** Adds the choice of the predicate */
  #addPredicate() {
    const box = this.getQxObject("predicate");
    this.#options.vocabulary.terms().forEach(({ iri, label, short, expects }) => {
      const entry = new qx.ui.form.ListItem(label, null, iri).set({ toolTipText: short });
      entry.setUserData("expects", expects);
      box.add(entry);
    });
    box.add(new qx.ui.form.ListItem(this.tr("Other …"), null, ""));
    this.#addRow(this.tr("This item"), [box, this.getQxObject("address")]);
    const show = () => this.getQxObject("address").setVisibility(this.#modelOf("predicate") ? "excluded" : "visible");
    box.addListener("changeSelection", event => {
      show();
      const expects = event.getData()[0]?.getUserData("expects");
      if (expects && !this.#options.statement && !this.#options.items.length) {
        this.#select("kind", expects === "iri" && this.#options.findEntry ? "entry" : expects);
      }
    });
    show();
  }

  /** Adds the choice of the object, with fields for each kind */
  #addObject() {
    const kinds = {
      item: this.tr("Item"),
      entry: this.tr("Entry in an authority file"),
      iri: this.tr("Address (URL or other IRI)"),
      text: this.tr("Text")
    };
    const box = this.getQxObject("kind");
    Object.entries(kinds)
      .filter(([kind]) => kind !== "entry" || this.#options.findEntry)
      .forEach(([kind, label]) => box.add(new qx.ui.form.ListItem(label, null, kind)));
    this.#addRow(this.tr("Related to"), [box]);
    const area = new qx.ui.container.Composite(new qx.ui.layout.Grow());
    for (const kind of Object.keys(kinds)) {
      this.#panes[kind] = new qx.ui.container.Composite(new qx.ui.layout.VBox(6)).set({ visibility: "excluded" });
      area.add(this.#panes[kind]);
    }
    this.add(area, { flex: 1 });

    const search = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    this.#options.libraries.forEach(({ id, name }) => this.getQxObject("library").add(new qx.ui.form.ListItem(name, null, id)));
    this.#select("library", this.#options.library);
    search.add(this.getQxObject("library"));
    search.add(this.getQxObject("search"), { flex: 1 });
    search.add(this.getQxObject("find"));
    this.#panes.item.add(search);
    this.#panes.item.add(this.getQxObject("found"), { flex: 1 });

    const entry = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    entry.add(this.getQxObject("entry-kind"));
    entry.add(this.getQxObject("entries"));
    this.#panes.entry.add(entry);
    this.#panes.entry.add(this.getQxObject("entry"));
    this.#panes.iri.add(this.getQxObject("iri"));
    this.#panes.text.add(this.getQxObject("text"));
    const language = new qx.ui.container.Composite(new qx.ui.layout.HBox(5));
    language.add(new qx.ui.basic.Label(this.tr("Language")).set({ alignY: "middle" }));
    language.add(this.getQxObject("language"));
    this.#panes.text.add(language);

    const show = () => Object.entries(this.#panes).forEach(([kind, pane]) => pane.setVisibility(kind === this.#modelOf("kind") ? "visible" : "excluded"));
    box.addListener("changeSelection", show);
    show();
  }

  /** Adds the fields for the time in which the relation exists */
  #addPeriod() {
    const row = this.#addRow(this.tr("From"), []);
    row.add(this.getQxObject("from"));
    row.add(new qx.ui.basic.Label(this.tr("until")).set({ alignY: "middle" }));
    row.add(this.getQxObject("until"));
    const hint = new qx.ui.basic.Label(this.tr("Optional. For example 1990, 1990-05 or 1990-05-03; 1990? if uncertain, 1990~ if approximate"));
    this.add(hint.set({ rich: true, font: "small", textColor: "text-muted" }));
  }

  /** Shows the present relation, or the items that are already chosen */
  #fill() {
    const { statement, name, items, library } = this.#options;
    this.#select("kind", "item");
    if (!statement) {
      this.#showFound(items);
      if (items.length > 1) {
        // The relation is for all of them, so there is nothing to choose
        [...this.#panes.item.getChildren()[0].getChildren(), this.getQxObject("found"), this.getQxObject("kind")].forEach(widget =>
          widget.setEnabled(false)
        );
      } else if (!items.length) {
        this.#find();
      }
      return;
    }
    const { predicate, kind, object, language, qualifiers } = statement;
    this.#select("predicate", predicate);
    if (this.#modelOf("predicate") !== predicate) {
      this.#select("predicate", "");
      this.getQxObject("address").setValue(predicate);
    }
    this.#select("kind", kind);
    if (kind === "item") {
      const [key, other] = object.split("/").reverse();
      this.#showFound([{ library: other ?? library, key, label: name || object }]);
      this.#select("library", other ?? library);
    } else {
      this.getQxObject(kind).setValue(object);
      this.getQxObject("language").setValue(language);
    }
    const { Period } = bibliograph.plugins.relations;
    this.getQxObject("from").setValue(Period.text(qualifiers, Period.START));
    this.getQxObject("until").setValue(Period.text(qualifiers, Period.END));
  }

  /** @returns {qx.ui.form.SelectBox} */
  @qx.decorator.Object()
  predicate() {
    return new qx.ui.form.SelectBox().set({ maxListHeight: 400, width: 200 });
  }

  /** @returns {qx.ui.form.TextField} a predicate that is not in the list */
  @qx.decorator.Object()
  address() {
    return new qx.ui.form.TextField().set({ placeholder: this.tr("Address of the predicate, or a short form such as cito:cites") });
  }

  /** @returns {qx.ui.form.SelectBox} */
  @qx.decorator.Object()
  kind() {
    return new qx.ui.form.SelectBox();
  }

  /** @returns {qx.ui.form.SelectBox} */
  @qx.decorator.Object()
  library() {
    return new qx.ui.form.SelectBox().set({ width: 150 });
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  search() {
    const field = new qx.ui.form.TextField().set({ placeholder: this.tr("Person, title or year") });
    field.addListener("keypress", event => {
      if (event.getKeyIdentifier() === "Enter") {
        this.#find();
      }
    });
    return field;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("find")
  findButton() {
    const button = new qx.ui.form.Button(this.tr("Search"));
    button.addListener("execute", () => this.#find());
    return button;
  }

  /** @returns {qx.ui.form.List} the items that were found. The selected one is the object */
  @qx.decorator.Object()
  found() {
    return new qx.ui.form.List().set({ height: null, minHeight: 60, allowGrowY: true });
  }

  /** @returns {qx.ui.form.SelectBox} what to look for in the authority files */
  @qx.decorator.Object("entry-kind")
  entryKind() {
    const box = new qx.ui.form.SelectBox().set({ width: 150 });
    const kinds = {
      person: this.tr("Person"),
      organization: this.tr("Organisation"),
      place: this.tr("Place"),
      journal: this.tr("Journal"),
      publisher: this.tr("Publisher")
    };
    Object.entries(kinds).forEach(([kind, label]) => box.add(new qx.ui.form.ListItem(label, null, kind)));
    return box;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object()
  entries() {
    const button = new qx.ui.form.Button(this.tr("Choose …"));
    button.addListener("execute", () =>
      this.#attempt(async () => {
        const result = await this.#options.findEntry(this.#modelOf("entry-kind"));
        if (result?.pids.length) {
          this.#entry = { pid: result.pids[0], name: result.name };
          this.getQxObject("entry").setValue(qx.bom.String.escape([result.name, result.pids[0]].filter(Boolean).join(" · ")));
        }
      })
    );
    return button;
  }

  /** @returns {qx.ui.basic.Label} the chosen entry */
  @qx.decorator.Object("entry")
  entryLabel() {
    return new qx.ui.basic.Label(this.tr("Nothing is chosen yet.")).set({ rich: true });
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  iri() {
    return new qx.ui.form.TextField().set({ placeholder: "https://" });
  }

  /** @returns {qx.ui.form.TextArea} */
  @qx.decorator.Object()
  text() {
    return new qx.ui.form.TextArea().set({ maxLength: 1000 });
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  language() {
    return new qx.ui.form.TextField().set({ width: 80, placeholder: this.tr("e.g. en") });
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  from() {
    return new qx.ui.form.TextField().set({ width: 110 });
  }

  /** @returns {qx.ui.form.TextField} */
  @qx.decorator.Object()
  until() {
    return new qx.ui.form.TextField().set({ width: 110 });
  }

  /** @returns {qx.ui.basic.Label} what is missing, or why something has failed */
  @qx.decorator.Object()
  message() {
    return new qx.ui.basic.Label("").set({ rich: true, textColor: "invalid", visibility: "excluded" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("cancel")
  cancelButton() {
    const button = new qx.ui.form.Button(this.tr("Cancel"));
    button.addListener("execute", () => this.close());
    return button;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.decorator.Object("save")
  saveButton() {
    const button = new qx.ui.form.Button(this.tr("Save")).set({ appearance: "primary-button" });
    button.addListener("execute", () => this.#attempt(() => this.#save()));
    return button;
  }

  // Helpers

  /**
   * @param {string} label
   * @param {qx.ui.core.Widget[]} widgets that share the space
   * @returns {qx.ui.container.Composite}
   */
  #addRow(label, widgets) {
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(6));
    row.add(new qx.ui.basic.Label(label).set({ width: 110, alignY: "middle" }));
    widgets.forEach(widget => row.add(widget, { flex: 1 }));
    this.add(row);
    return row;
  }

  /**
   * @param {string} id of a select box
   * @returns {string|undefined} what is selected
   */
  #modelOf(id) {
    return this.getQxObject(id).getSelection()[0]?.getModel();
  }

  /**
   * @param {string} id of a select box
   * @param {string} model
   */
  #select(id, model) {
    const box = this.getQxObject(id);
    const entry = box.getChildren().find(each => each.getModel() === model);
    if (entry) {
      box.setSelection([entry]);
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async #find() {
    const number = ++this.#searches;
    await this.#attempt(async () => {
      const found = await this.#options.find(this.#modelOf("library"), (this.getQxObject("search").getValue() ?? "").trim());
      if (number === this.#searches && !this.isDisposed()) {
        const { item, library } = this.#options;
        this.#showFound(found.filter(each => each.key !== item || each.library !== library), false);
      }
    });
  }

  /**
   * @param {Choice[]} items
   * @param {boolean} [isChosen] whether the first one is selected
   */
  #showFound(items, isChosen = true) {
    const list = this.getQxObject("found");
    list.removeAll().forEach(entry => entry.destroy());
    items.forEach(item => list.add(new qx.ui.form.ListItem(item.label || item.key, null, item)));
    if (isChosen && items.length) {
      list.setSelection([list.getChildren()[0]]);
    }
  }

  /**
   * @param {() => unknown} work may be asynchronous
   * @returns {Promise<void>}
   */
  async #attempt(work) {
    this.#report("");
    try {
      await work();
    } catch (error) {
      this.#report(error.message);
    }
  }

  /**
   * @param {string} text
   */
  #report(text) {
    if (!this.isDisposed()) {
      this.getQxObject("message").set({ value: qx.bom.String.escape(String(text)), visibility: text ? "visible" : "excluded" });
    }
  }

  /**
   * What the user has chosen as objects
   *
   * @returns {Array<{kind: "item"|"iri"|"text", object: string, language: string, datatype: string}>}
   */
  #objects() {
    const { items, library, statement } = this.#options;
    const value = id => (this.getQxObject(id).getValue() ?? "").trim();
    switch (this.#modelOf("kind")) {
      case "item": {
        const chosen = items.length > 1 ? items : this.getQxObject("found").getSelection().map(entry => entry.getModel());
        return chosen.map(item => ({
          kind: "item",
          object: item.library === library ? item.key : `${item.library}/${item.key}`,
          language: "",
          datatype: ""
        }));
      }
      case "entry":
        return this.#entry ? [{ kind: "iri", object: this.#entry.pid, language: "", datatype: "" }] : [];
      case "iri":
        return value("iri") ? [{ kind: "iri", object: value("iri"), language: "", datatype: "" }] : [];
      default: {
        // A type that cannot be edited here stays as long as there is no language
        const language = value("language");
        const datatype = language || statement?.kind !== "text" ? "" : statement.datatype;
        return value("text") ? [{ kind: "text", object: value("text"), language, datatype }] : [];
      }
    }
  }

  /** Checks what the user has entered, and closes the window */
  #save() {
    const { statement, vocabulary } = this.#options;
    const predicate = this.#modelOf("predicate") || vocabulary.expand(this.getQxObject("address").getValue() ?? "");
    // The same rule as on the server, see `Iri` in library_api.py
    const isIri = text => /^[A-Za-z][A-Za-z0-9+.-]{0,30}:[^\s<>"{}|\\^`]{1,1000}$/.test(text);
    if (!isIri(predicate)) {
      throw new Error(this.tr("Please enter the full address of the predicate.").toString());
    }
    const objects = this.#objects();
    if (!objects.length) {
      throw new Error(this.tr("Please choose what this item is related to.").toString());
    }
    if (objects.some(({ kind, object }) => kind === "iri" && !isIri(object))) {
      throw new Error(this.tr("Please enter a full address, such as https://example.org/page.").toString());
    }
    const [from, until] = ["from", "until"].map(id => this.getQxObject(id).getValue() ?? "");
    const qualifiers = bibliograph.plugins.relations.Period.change(statement?.qualifiers ?? [], from, until);
    if (!qualifiers) {
      throw new Error(this.tr("Please enter dates as 1990, 1990-05 or 1990-05-03.").toString());
    }
    const { id = "", subject = "" } = statement ?? {};
    this.#answer.resolve(objects.map(object => ({ predicate, ...object, id, subject, qualifiers })));
    this.close();
  }
}
