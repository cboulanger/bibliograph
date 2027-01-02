/**
 * The form for one item, built from the schema of the library. Changes are saved when the user leaves a field.
 *
 * Object IDs:
 *
 * - `title`: persons, year and title of the item, above the form
 * - `message`: what is selected, and whether saving was successful
 * - `main`: the page with the fields `type`, `creators` and `field-<name>`. `linked-field-<name>` replaces a field with a
 *   linked name, see {@link bibliograph.plugins.references.LinkedName}, and `links-field-<name>` is the button to edit links
 *   `holdings` contains the fields for the library catalog and the call number, or the list that replaces them, see
 *   {@link bibliograph.plugins.references.HoldingsField}
 *   Without the right to change the item, `main` has only `reader`, see {@link bibliograph.plugins.references.ItemReader}, and
 *   there is no page `about`
 * - `about`: the page with long texts, also `field-<name>`, and `tags`, see {@link bibliograph.plugins.references.TagsField}
 * - `people`: who has created and changed the item, at the end of `about`, or of `main` without the right to change it, see
 *   {@link bibliograph.plugins.references.PeopleLine}
 * - `notes`, `attachments`: pages with a list, see {@link bibliograph.plugins.references.ChildrenPage}
 * - `toolbar`: below the form, with `main`, `about`, `notes` and `attachments`, which show the pages
 * - the pages of other plugins have the ID of the contribution, and so have their buttons below `toolbar`
 * - `window-<id>`: the browser window with a page that the user has moved there. The page keeps its own ID. The window has
 *   `message`, which repeats the one of the editor
 * - `elsewhere`: tells that all pages are in browser windows
 */
@qx.define.Class({
  events: {
    edited: "qx.event.type.Data",
    convert: "qx.event.type.Data",

    /** The user has chosen a page. The data is its ID */
    choosePage: "qx.event.type.Data",

    /** The browser has not allowed a window for a page */
    blocked: "qx.event.type.Event"
  },
  include: [qx.locale.MTranslation]
})
class Editor extends qx.ui.container.Composite {
  /**
   * The parts of the item that the form shows: how to read and fill the widget, the value that the user has started from,
   * and how many changes are being saved
   *
   * @type {Map<string, {get: () => unknown, set: (item: object, isOther: boolean) => void, shown: unknown, saving: number,
   *   widget: qx.ui.core.Widget}>}
   */
  #parts = new Map();

  /** @type {{key: string, type: string}|null} */
  #item = null;

  /** @type {string} what the present form was built for */
  #built = "";

  /** @type {qx.ui.container.Composite} the fields of the page `main` */
  #form;

  /** @type {bibliograph.plugins.references.ItemReader} replaces the form if the user cannot change the item */
  #reader;

  /** @type {qx.ui.container.Composite} what is on the page `main` */
  #content;

  /** @type {qx.ui.container.Composite} what is on the page `about` */
  #details;

  /** @type {qx.ui.container.Composite} the long texts of the page `about` */
  #texts;

  /** @type {qx.ui.container.Composite} the tags on the page `about` */
  #tags;

  /** @type {{notes: bibliograph.plugins.references.ChildrenPage, attachments: bibliograph.plugins.references.ChildrenPage}} */
  #children;

  /** @type {qx.ui.container.Stack} */
  #pages = new qx.ui.container.Stack();

  /** @type {qx.ui.form.RadioGroup} the buttons that show the pages. None is selected while all pages are in browser windows */
  #buttons = new qx.ui.form.RadioGroup().set({ allowEmptySelection: true });

  /** @type {string} ID of the page that was shown before the present one */
  #before = "main";

  /** @type {string|null} ID of a page to show as soon as there is an item, because its library may not have the page */
  #wanted = null;

  /** @type {Map<string, {native: qx.ui.window.NativeWindow, page: qx.ui.core.Widget}>} the pages in browser windows, by their IDs */
  #windows = new Map();

  /** @type {Page[]} what other plugins contribute */
  #others = [];

  /** @type {qx.ui.core.Widget[]} the widgets of the form that have an object ID */
  #fields = [];

  /**
   * The fields with names that can be linked
   *
   * @type {Map<string, {field: qx.ui.form.AbstractField, linked: bibliograph.plugins.references.LinkedName}>}
   */
  #names = new Map();

  /** @type {bibliograph.plugins.references.Editor.Linker} */
  #linker = Editor.#linkerOf(null, []);

  /** @type {bibliograph.plugins.references.HoldingsField|null} */
  #holdings = null;

  /** @type {EditHoldings} */
  #editHoldings;

  /** Whether the program is filling in the fields */
  #filling = false;

  /**
   * @param {{notes: bibliograph.plugins.references.ChildrenPage, attachments: bibliograph.plugins.references.ChildrenPage}} children
   *   pages that this one then owns
   * @typedef {(holdings: bibliograph.plugins.references.Holdings.Holding[], linker: Linker) =>
   *   Promise<bibliograph.plugins.references.Holdings.Holding[]|null>} EditHoldings
   * @param {EditHoldings} editHoldings lets the user edit the catalogues of an item
   */
  constructor(children, editHoldings) {
    super(new qx.ui.layout.VBox());
    this.set({ minWidth: 300, minHeight: 100 });
    this.#children = children;
    this.#editHoldings = editHoldings;
    const header = new qx.ui.toolbar.ToolBar();
    header.add(this.getQxObject("title"), { flex: 1 });
    this.add(header);
    this.add(this.getQxObject("message"));
    this.#pages.add(this.getQxObject("main"));
    this.#pages.add(this.getQxObject("about"));
    for (const [id, page] of Object.entries(children)) {
      this.#pages.add(page);
      this.addOwnedQxObject(page, id);
    }
    this.add(this.#pages, { flex: 1 });
    this.add(this.getQxObject("elsewhere"), { flex: 1 });
    this.add(this.getQxObject("toolbar"));
    this.getQxObject("title").addListener("changeValue", () => this.#windows.forEach((_, id) => this.#showCaption(id)));
    this.#showAnother();
    this.clear();
  }

  /** @returns {qx.ui.basic.Label} persons, year and title of the item */
  @qx.define.Object()
  title() {
    return new qx.ui.basic.Label().set({ font: "bold", padding: 5, allowGrowX: true });
  }

  /** @returns {qx.ui.container.Scroll} */
  @qx.define.Object()
  main() {
    // Pairs of a label and a field, two in each row
    const layout = new qx.ui.layout.Grid(8, 6);
    [0, 2].forEach(column => layout.setColumnMaxWidth(column, 140));
    [1, 3].forEach(column => layout.setColumnFlex(column, 1));
    this.#form = new qx.ui.container.Composite(layout).set({ padding: 10 });
    this.#reader = new bibliograph.plugins.references.ItemReader();
    this.#reader.exclude();
    this.#content = new qx.ui.container.Composite(new qx.ui.layout.VBox());
    this.#content.add(this.#form);
    this.#content.add(this.#reader);
    const main = new qx.ui.container.Scroll(this.#content);
    main.addOwnedQxObject(this.#reader, "reader");
    return main;
  }

  /** @returns {qx.ui.container.Scroll} */
  @qx.define.Object()
  about() {
    this.#texts = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    this.#tags = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    const columns = new qx.ui.container.Composite(new qx.ui.layout.HBox(10)).set({ padding: 10 });
    // Texts get more space than tags
    [[this.#texts, 2], [this.#tags, 1]].forEach(([column, flex]) => {
      column.setWidth(100 * flex);
      columns.add(column, { flex });
    });
    this.#details = new qx.ui.container.Composite(new qx.ui.layout.VBox());
    this.#details.add(columns, { flex: 1 });
    return new qx.ui.container.Scroll(this.#details);
  }

  /** @returns {bibliograph.plugins.references.PeopleLine} */
  @qx.define.Object()
  people() {
    return new bibliograph.plugins.references.PeopleLine();
  }

  /**
   * Shows who has created and changed the item
   *
   * @param {bibliograph.plugins.references.PeopleLine.Contributor[]} people
   */
  showPeople(people) {
    this.getQxObject("people").showPeople(people);
  }

  /** @returns {qx.ui.toolbar.ToolBar} */
  @qx.define.Object()
  toolbar() {
    const toolbar = new qx.ui.toolbar.ToolBar();
    this.#addPageButton(toolbar, "main", this.tr("Main"));
    this.#addPageButton(toolbar, "about", this.tr("About"));
    this.#addPageButton(toolbar, "notes", this.tr("Notes"));
    this.#addPageButton(toolbar, "attachments", this.tr("Attachments"));
    this.#buttons.addListener("changeSelection", event => {
      const [old] = event.getOldData();
      this.#before = old?.getModel() ?? this.#before;
      this.#showSelected();
    });
    return toolbar;
  }

  /** Shows the page whose button is selected */
  #showSelected() {
    const [button] = this.#buttons.getSelection();
    if (button) {
      this.#pages.setSelection([this.getQxObject(button.getModel())]);
    } else {
      this.#pages.resetSelection();
    }
    const hasItem = this.getQxObject("toolbar").isVisible();
    this.#pages.setVisibility(hasItem && button ? "visible" : "excluded");
    this.getQxObject("elsewhere").setVisibility(hasItem && !button ? "visible" : "excluded");
  }

  /** Shows the page that was shown before, or the first one that is not in a browser window */
  #showAnother() {
    const buttons = this.#buttons.getChildren().filter(button => button.isVisible() && !button.isDetached());
    const next = buttons.find(button => button.getModel() === this.#before) ?? buttons[0];
    this.#buttons.setSelection(next ? [next] : []);
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  elsewhere() {
    const text = this.tr("All pages are in windows of their own. Close one to see it here again.");
    return new qx.ui.basic.Label(text).set({ rich: true, padding: 10, textColor: "text-muted", visibility: "excluded" });
  }

  // Pages in browser windows

  /**
   * Moves a page to a browser window. Browsers allow this only as a reaction to a click. The page goes on to show the item in
   * the editor. When the user closes the window, the page returns.
   *
   * @param {string} id of the page
   */
  #detach(id) {
    const page = this.getQxObject(id);
    const button = this.getQxObject("toolbar").getQxObject(id);
    const native = new qx.ui.window.NativeWindow().set(Editor.#boundsOf(page));
    if (!native.open()) {
      native.destroy();
      this.fireEvent("blocked");
      return;
    }
    page.save?.();
    button.setDetached(true);
    this.#windows.set(id, { native, page });
    this.addOwnedQxObject(native, `window-${id}`);
    this.#pages.remove(page);
    const content = new qx.ui.container.Composite(new qx.ui.layout.VBox()).set({ backgroundColor: "background-application" });
    content.add(this.#repeatMessage(native));
    content.add(page, { flex: 1 });
    page.show();
    native.add(content, { edge: 0 });
    this.#showCaption(id);
    this.#showAnother();
    this.#tellPage();
    native.addListenerOnce("close", () => this.#attach(id));
  }

  /**
   * Takes a page back whose window was closed, and shows it
   *
   * @param {string} id
   */
  #attach(id) {
    const { native, page } = this.#windows.get(id);
    const button = this.getQxObject("toolbar").getQxObject(id);
    this.#windows.delete(id);
    button.setDetached(false);
    this.removeOwnedQxObject(native);
    // The page is gone if the plugin that it comes from was switched off
    if (!page.isDisposed() && page.getLayoutParent()) {
      page.save?.();
      this.#pages.add(page);
      if (button.isVisible()) {
        this.#buttons.setSelection([button]);
        this.#tellPage();
      }
      // A field does not notice that the user has left it if its window is closed
      [...this.#parts.keys()].forEach(part => this.#edited(part));
    }
    this.#showSelected();
    // Not now, because the window is still being closed
    qx.event.Timer.once(() => native.destroy(), this, 0);
  }

  /** Tells which page is shown, after the user has changed it */
  #tellPage() {
    const [button] = this.#buttons.getSelection();
    if (button) {
      this.fireDataEvent("choosePage", button.getModel());
    }
  }

  /** Closes the browser windows. The pages return to the editor */
  closeWindows() {
    [...this.#windows.values()].forEach(({ native }) => native.close());
  }

  /**
   * @param {string} id of a page in a browser window
   */
  #showCaption(id) {
    const name = this.getQxObject("toolbar").getQxObject(id).getName();
    const title = this.getQxObject("title").getValue();
    this.#windows.get(id).native.setCaption(title ? `${name} – ${title}` : String(name));
  }

  /**
   * @param {qx.ui.window.NativeWindow} native
   * @returns {qx.ui.basic.Label} the message of the editor, for users who look at the browser window
   */
  #repeatMessage(native) {
    const message = this.getQxObject("message");
    const label = new qx.ui.basic.Label().set({ rich: true, padding: 10 });
    ["value", "visibility", "textColor"].forEach(property => message.bind(property, label, property));
    native.addOwnedQxObject(label, "message");
    return label;
  }

  /**
   * @param {qx.ui.core.Widget} page
   * @returns {{width: number, height: number, screenLeft: number, screenTop: number}} where the page is on the screen. The
   *   window is higher than a small editor
   */
  static #boundsOf(page) {
    const { left, top, width, height } = page.getContentElement().getDomElement().getBoundingClientRect();
    // The browser's tabs and toolbars are above the page
    const border = (window.outerWidth - window.innerWidth) / 2;
    return {
      width: Math.round(width),
      height: Math.max(Math.round(height), 400),
      screenLeft: Math.round(window.screenX + border + left),
      screenTop: Math.round(window.screenY + window.outerHeight - window.innerHeight - border + top)
    };
  }

  /** @returns {qx.ui.core.Widget[]} all pages, also those in browser windows */
  #allPages() {
    return this.#buttons.getChildren().map(button => this.getQxObject(button.getModel()));
  }

  /**
   * Shows the pages, or hides them while there is no item
   *
   * @param {boolean} hasItem
   */
  #setPagesVisible(hasItem) {
    this.getQxObject("toolbar").setVisibility(hasItem ? "visible" : "excluded");
    this.#windows.forEach(({ page }) => page.setVisibility(hasItem ? "visible" : "excluded"));
    this.#showSelected();
  }

  /**
   * @param {qx.ui.toolbar.ToolBar} toolbar
   * @param {string} id of the page
   * @param {string} label
   */
  #addPageButton(toolbar, id, label) {
    const button = new bibliograph.plugins.references.PageButton(id, label);
    button.addListener("detach", () => this.#detach(id));
    button.addListener("recall", () => this.#windows.get(id).native.toFront());
    button.addListener("execute", () => this.#tellPage());
    this.#buttons.add(button);
    toolbar.add(button);
    toolbar.addOwnedQxObject(button, id);
  }

  /** @returns {qx.ui.container.Stack} the container of the pages */
  getPages() {
    return this.#pages;
  }

  /**
   * Offers the pages of other plugins. Their widgets are in the container already.
   *
   * @typedef {{id: string, label: string, show: (item: object|null, editable: boolean, setNumber: (number: number) => void) => void,
   *   isOffered: (schema: bibliograph.plugins.references.Schema.SchemaData) => boolean}} Page
   * @param {Page[]} pages
   */
  setOtherPages(pages) {
    const toolbar = this.getQxObject("toolbar");
    for (const { id } of this.#others.filter(page => !pages.includes(page))) {
      const button = toolbar.getQxObject(id);
      this.#withdraw(button);
      this.#buttons.remove(button);
      toolbar.removeOwnedQxObject(button);
      button.destroy();
    }
    pages.filter(page => !this.#others.includes(page)).forEach(({ id, label }) => this.#addPageButton(toolbar, id, label));
    this.#others = [...pages];
  }

  /**
   * Hides the button of a page that goes away. If the page is shown, another one takes its place, and its window is closed
   *
   * @param {bibliograph.plugins.references.PageButton} button
   */
  #withdraw(button) {
    button.exclude();
    this.#windows.get(button.getModel())?.native.close();
    if (this.#buttons.isSelected(button)) {
      this.#showAnother();
    }
  }

  /**
   * Shows the item on the pages of other plugins, as far as the library has them
   *
   * @param {bibliograph.plugins.references.Draft.Item} item
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {boolean} editable
   * @param {string[]} withheld
   */
  #showOthers(item, schema, editable, withheld) {
    for (const { id, isOffered, show } of this.#others) {
      const offered = isOffered(schema) && !withheld.includes(id);
      this.#offer(id, offered);
      show(offered ? item : null, editable, number => this.#item?.key === item.key && this.#showNumber(id, number));
    }
  }

  /**
   * Shows beside the name of a page of another plugin how much is on it
   *
   * @param {string} id
   * @param {number} number
   */
  #showNumber(id, number) {
    this.getQxObject("toolbar").getQxObject(id)?.showNumber(number);
  }

  /**
   * Shows a page, if the library has it. If it is in a browser window, this comes to the front. While there is no item, the page
   * waits for the next one
   *
   * @param {string} id of the page, for example `main`
   * @returns {boolean} false if there is no such page
   */
  showPage(id) {
    const button = this.#buttons.getChildren().find(each => each.getModel() === id);
    if (!button) {
      return false;
    }
    if (!this.#item) {
      this.#wanted = id;
    } else if (!button.isVisible()) {
      return false;
    }
    if (button.isDetached()) {
      this.#windows.get(id).native.toFront();
    } else if (button.isVisible()) {
      this.#buttons.setSelection([button]);
    }
    return true;
  }

  /**
   * Shows the button of a page, or hides it if the library does not have the page
   *
   * @param {string} id
   * @param {boolean} offered
   */
  #offer(id, offered) {
    const button = this.getQxObject("toolbar").getQxObject(id);
    if (offered) {
      button.show();
    } else {
      this.#withdraw(button);
    }
  }

  /**
   * Shows beside the names of the pages how many notes and attachments the item has
   *
   * @param {number} notes
   * @param {number} attachments
   */
  showNumbers(notes, attachments) {
    const toolbar = this.getQxObject("toolbar");
    toolbar.getQxObject("notes").showNumber(notes);
    toolbar.getQxObject("attachments").showNumber(attachments);
  }

  /** Removes the notes and attachments, which are loaded separately */
  #clearChildren() {
    Object.values(this.#children).forEach(page => page.clear());
    this.showNumbers(0, 0);
  }

  /** @returns {qx.ui.basic.Label} what is selected, and whether saving was successful */
  @qx.define.Object()
  message() {
    return new qx.ui.basic.Label().set({ rich: true, padding: 10, visibility: "excluded" });
  }

  /**
   * Shows a message above the form.
   *
   * @param {string} text plain text, empty to remove the message. Addresses in it become links
   * @param {boolean} [isError]
   */
  showMessage(text, isError = false) {
    this.getQxObject("message").set({
      value: bibliograph.api.toHtml(String(text)),
      visibility: text ? "visible" : "excluded",
      textColor: isError ? "invalid" : null
    });
  }

  /**
   * Sets how users link names. The form is built again when `show` is called next, also for the same item.
   *
   * @typedef {{printed: string[], kind: string, pids: string[], editable: boolean, isSingle?: boolean}} LinksOptions
   * @typedef {{printed: string[], pids: string[], name: string}} Links
   * @typedef {(options: LinksOptions) => Promise<Links|null>} EditLinks
   * @typedef {{edit: EditLinks|null, label: (pid: string) => string}} Linker
   * @param {EditLinks|null} edit null removes the buttons
   * @param {Array<{prefix: string, label: string}>} files authority files, by the beginning of their identifiers
   */
  setLinker(edit, files) {
    this.#linker = Editor.#linkerOf(edit, files);
    this.#built = "";
  }

  /**
   * @param {EditLinks|null} edit
   * @param {Array<{prefix: string, label: string}>} files
   * @returns {Linker}
   */
  static #linkerOf(edit, files) {
    return { edit, label: pid => bibliograph.plugins.references.LinkedName.fileOf(pid, files) };
  }

  /** Removes the form */
  clear() {
    this.#item = null;
    this.getQxObject("title").setValue("");
    this.#clearChildren();
    this.#others.forEach(({ id, show }) => {
      show(null, false, () => {});
      this.#showNumber(id, 0);
    });
    this.#setPagesVisible(false);
  }

  /**
   * Shows an item. If it is the present one, fields that the user is just changing stay as they are.
   *
   * @param {bibliograph.plugins.references.Draft.Item} item
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {boolean} editable
   * @param {string[]} withheld IDs of pages of other plugins that the user may not see
   */
  show(item, schema, editable, withheld = []) {
    const other = this.#item?.key !== item.key;
    const isEmpty = other || !this.#built;
    if (other) {
      this.#others.forEach(({ id }) => this.#showNumber(id, 0));
    }
    const form = !editable ? "reader" : JSON.stringify([item.type, Object.keys(item.fields).filter(name => !schema.types[item.type]?.fields.includes(name))]);
    if (form !== this.#built) {
      this.#removeForm();
      if (editable) {
        this.#build(item, schema);
      }
      this.#form.setVisibility(editable ? "visible" : "excluded");
      this.#reader.setVisibility(editable ? "excluded" : "visible");
      this.#built = form;
    }
    if (!editable) {
      this.#reader.show(item, schema, this.#linker.label);
    }
    this.#item = item;
    this.#filling = true;
    const { Draft } = bibliograph.plugins.references;
    for (const [part, entry] of this.#parts) {
      if (isEmpty) {
        entry.saving = 0;
      }
      if (isEmpty || (!entry.saving && Draft.equal(entry.get(), entry.shown))) {
        entry.set(item, isEmpty);
        entry.shown = Draft.part(item, part);
        entry.widget.setValid?.(true);
      }
    }
    this.#filling = false;
    this.#showLinks(item);
    const place = editable ? this.#details : this.#content;
    if (this.getQxObject("people").getLayoutParent() !== place) {
      place.add(this.getQxObject("people"));
    }
    this.#offer("about", editable);
    this.#offer("notes", Boolean(schema.types.note));
    this.#offer("attachments", Boolean(schema.types.attachment));
    this.#showOthers(item, schema, editable, withheld);
    this.getQxObject("title").setValue(bibliograph.plugins.references.Schema.describe(schema, item));
    this.#setPagesVisible(true);
    if (this.#wanted) {
      const wanted = this.#wanted;
      this.#wanted = null;
      this.showPage(wanted);
    }
    if (other) {
      // They are loaded separately
      this.showPeople([]);
      this.#clearChildren();
      this.#allPages().forEach(page => page.scrollToY?.(0));
    }
  }

  /**
   * Ends the saving of parts that the event `edited` has announced. Call `show` afterwards.
   *
   * @param {string[]} parts
   */
  settle(parts) {
    for (const part of parts) {
      const entry = this.#parts.get(part);
      if (entry) {
        entry.saving = Math.max(0, entry.saving - 1);
      }
    }
  }

  /**
   * Marks parts as not saved. The text stays, so that the user can correct it.
   *
   * @param {string[]} parts
   * @param {bibliograph.plugins.references.Draft.Item} item what is saved
   */
  markUnsaved(parts, item) {
    for (const part of parts) {
      const entry = this.#parts.get(part);
      if (entry) {
        entry.shown = bibliograph.plugins.references.Draft.part(item, part);
        entry.widget.setValid?.(false);
      }
    }
  }

  /**
   * Shows the type that the item has, if the user has chosen another one that was not saved.
   *
   * @param {bibliograph.plugins.references.Draft.Item} item
   */
  showType(item) {
    this.#filling = true;
    this.#parts.get("type")?.set(item);
    this.#filling = false;
  }

  /** Removes the fields */
  #removeForm() {
    this.#fields.forEach(widget => widget.getQxOwner().removeOwnedQxObject(widget));
    this.#fields = [];
    this.#names.clear();
    this.#holdings = null;
    [this.#form, this.#texts, this.#tags].forEach(part => part.removeAll().forEach(widget => widget.destroy()));
    this.#parts.clear();
  }

  /**
   * Creates the fields
   *
   * @param {object} item
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   */
  #build(item, schema) {
    const { Schema, CreatorsField } = bibliograph.plugins.references;
    const info = schema.types[item.type] ?? { fields: [], creators: [] };
    // Fields that the schema does not know, from another system
    const names = [...info.fields, ...Object.keys(item.fields).filter(name => !info.fields.includes(name))];
    const [main, about] = [this.getQxObject("main"), this.getQxObject("about")];
    let row = 0;
    let column = 0;
    const add = (label, widget, id, { isWide = false, linked, edit } = {}) => {
      if (isWide && column) {
        row++;
        column = 0;
      }
      const text = new qx.ui.basic.Label(label).set({ rich: true, textAlign: "right", paddingTop: 4, buddy: widget });
      this.#form.add(text, { row, column });
      let cell = widget;
      if (linked) {
        cell = new qx.ui.container.Composite(new qx.ui.layout.HBox(4));
        cell.add(widget, { flex: 1 });
        cell.add(linked, { flex: 1 });
        this.#own(main, linked, `linked-${id}`);
      }
      if (edit) {
        cell.add(edit);
        this.#own(main, edit, `links-${id}`);
      }
      this.#own(main, widget, id);
      this.#form.add(cell, { row, column: column + 1, colSpan: isWide ? 3 : 1 });
      if (isWide || column) {
        row++;
        column = 0;
      } else {
        column = 2;
      }
    };
    const addText = (part, label, widget, id) => {
      part.add(new qx.ui.basic.Label(label).set({ buddy: widget }));
      part.add(widget.set({ minHeight: 60 }), { flex: 1 });
      this.#own(about, widget, id);
    };

    const type = new qx.ui.form.SelectBox();
    const types = Schema.types(schema);
    if (!schema.types[item.type]) {
      types.unshift({ type: item.type, label: item.type });
    }
    types.forEach(entry => type.add(new qx.ui.form.ListItem(entry.label, null, entry.type)));
    type.setModelSelection([item.type]);
    type.addListener("changeSelection", () => {
      const chosen = type.getSelection()[0]?.getModel();
      if (!this.#filling && chosen && chosen !== this.#item.type) {
        this.fireDataEvent("convert", chosen);
      }
    });
    add(this.tr("Type"), type, "type");
    this.#parts.set("type", {
      widget: type,
      shown: item.type,
      saving: 0,
      // The type changes only together with the fields, see the event `convert`
      get: () => this.#parts.get("type").shown,
      set: ({ type: name }) => type.setModelSelection([name])
    });

    const { FIELDS } = bibliograph.plugins.references.Holdings;
    const hasHoldings = schema.statements && FIELDS.every(name => info.fields.includes(name));
    names.forEach((name, index) => {
      if (!hasHoldings || !FIELDS.includes(name)) {
        this.#addField(name, schema, add, (...field) => addText(this.#texts, ...field));
      } else if (!this.#holdings) {
        this.#addHoldings(schema, add);
      }
      if (index === 0 && info.creators.length) {
        const creators = new CreatorsField(info.creators, role => Schema.label(schema, "creators", role), this.#linker);
        creators.addListener("edited", () => this.#edited("creators"));
        add(this.tr("Persons"), creators, "creators", { isWide: true });
        this.#parts.set("creators", {
          widget: creators,
          shown: null,
          saving: 0,
          get: () => creators.getCreators(),
          set: ({ creators: value }, isOther) => {
            const { Draft } = bibliograph.plugins.references;
            // Rebuilding the rows would take away the focus
            if (isOther || !Draft.equal(creators.getCreators(), Draft.part({ creators: value }, "creators"))) {
              creators.setCreators(value);
            } else {
              creators.showNames(value);
            }
          }
        });
      }
    });

    this.#texts.setVisibility(this.#texts.hasChildren() ? "visible" : "excluded");
    const tags = new bibliograph.plugins.references.TagsField(true);
    tags.addListener("edited", () => this.#edited("tags"));
    this.#tags.add(new qx.ui.basic.Label(this.tr("Tags")).set({ buddy: tags.getQxObject("add") }));
    this.#tags.add(tags);
    this.#own(about, tags, "tags");
    this.#parts.set("tags", {
      widget: tags,
      shown: null,
      saving: 0,
      get: () => tags.getTags(),
      set: ({ tags: value }, isOther) => {
        tags.setTags(value);
        if (isOther) {
          tags.clearInput();
        }
      }
    });
  }

  /**
   * @param {string} name
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {(label: string, widget: qx.ui.core.Widget, id: string, options: {isWide: boolean,
   *   linked?: qx.ui.core.Widget, edit?: qx.ui.core.Widget}) => void} add
   * @param {(label: string, widget: qx.ui.core.Widget, id: string) => void} addText
   */
  #addField(name, schema, add, addText) {
    const { Schema } = bibliograph.plugins.references;
    const long = schema.fields[name]?.kind === "long";
    const field = long ? new qx.ui.form.TextArea() : new qx.ui.form.TextField();
    const part = `field:${name}`;
    field.addListener("changeValue", () => this.#edited(part));
    let linked;
    let edit;
    const kind = schema.fields[name]?.names;
    if (kind && !long) {
      linked = new bibliograph.plugins.references.LinkedName(this.#linker.label);
      linked.addListener("unlink", () => this.#changeLinks(name, { printed: [this.#parts.get(part).get()], pids: [] }));
      linked.getQxObject("unlink").setVisibility(!this.#linker.edit ? "visible" : "excluded");
      this.#names.set(name, { field, linked });
      if (this.#linker.edit) {
        edit = new qx.ui.form.Button("…").set({ toolTipText: this.tr("Links of this name"), padding: [0, 6] });
        edit.addListener("execute", () => this.#editLinks(name, kind));
      }
    }
    const label = Schema.label(schema, "fields", name);
    if (long) {
      addText(label, field, `field-${name}`);
    } else {
      add(label, field, `field-${name}`, { isWide: Schema.isWide(schema, name), linked, edit });
    }
    this.#parts.set(part, {
      widget: field,
      shown: "",
      saving: 0,
      get: () => (field.getValue() ?? "").trim(),
      set: ({ fields }) => field.setValue(fields[name] ?? "")
    });
  }

  /**
   * Adds the fields for the library catalog and the call number, and the list that replaces them
   *
   * @param {bibliograph.plugins.references.Schema.SchemaData} schema
   * @param {(label: string, widget: qx.ui.core.Widget, id: string, options: {isWide: boolean}) => void} add
   */
  #addHoldings(schema, add) {
    const { Holdings, HoldingsField } = bibliograph.plugins.references;
    const [catalog, callNumber] = Holdings.FIELDS.map(name => {
      let part;
      this.#addField(name, schema, (label, field, id) => {
        part = { label, field };
        this.#own(this.getQxObject("main"), field, id);
      });
      return part;
    });
    this.#holdings = new HoldingsField({
      catalog: catalog.field,
      callNumber: callNumber.field,
      label: callNumber.label,
      fileOf: this.#linker.label
    });
    this.#holdings.addListener("edit", () => this.#changeHoldings());
    add(catalog.label, this.#holdings, "holdings", { isWide: true });
  }

  /**
   * Lets the user edit the catalogues with the item. What is in the two fields becomes the first entry.
   *
   * @returns {Promise<void>}
   */
  async #changeHoldings() {
    const { Draft, Holdings } = bibliograph.plugins.references;
    const { key } = this.#item;
    const widget = this.#holdings;
    const from = Draft.part(this.#item, "statements");
    const [name, callNumber] = Holdings.FIELDS.map(field => this.#parts.get(`field:${field}`).get());
    const stored = Holdings.read(from);
    const isNew = !stored.length && Boolean(name || callNumber);
    const holdings = await this.#editHoldings(isNew ? [{ name, callNumber, pid: null, statement: null }] : stored, this.#linker);
    if (!holdings || this.#item?.key !== key || widget.isDisposed()) {
      return;
    }
    const to = Holdings.write(from, holdings);
    const changes = Draft.equal(from, to) ? {} : { statements: { from, to } };
    const [first] = holdings;
    this.#fill(Holdings.FIELDS[0], first?.name ?? "", changes);
    this.#fill(Holdings.FIELDS[1], first?.callNumber ?? "", changes);
    if (Object.keys(changes).length) {
      this.fireDataEvent("edited", changes);
    }
  }

  /**
   * Changes the text of a field, as a part of a change that is announced afterwards
   *
   * @param {string} name of the field
   * @param {string} text
   * @param {Record<string, {from: unknown, to: unknown}>} changes to which this one is added
   */
  #fill(name, text, changes) {
    const entry = this.#parts.get(`field:${name}`);
    if (text !== entry.get()) {
      this.#filling = true;
      entry.widget.setValue(text);
      this.#filling = false;
      changes[`field:${name}`] = { from: entry.shown, to: text };
      entry.shown = text;
      entry.saving++;
    }
  }

  /**
   * Lets the user edit the links and the printed name of a field
   *
   * @param {string} name of the field
   * @param {string} kind
   * @returns {Promise<void>}
   */
  async #editLinks(name, kind) {
    const { key } = this.#item;
    const { field } = this.#names.get(name);
    const printed = [this.#parts.get(`field:${name}`).get()];
    const result = await this.#linker.edit({ printed, kind, pids: this.#item.pids[name] ?? [], editable: true });
    if (result && this.#item?.key === key && !field.isDisposed()) {
      this.#changeLinks(name, result);
    }
  }

  /**
   * Announces other links and another printed name as one change, so that no version in between is saved
   *
   * @param {string} name of the field
   * @param {{printed: string[], pids: string[]}} links
   */
  #changeLinks(name, { printed: [text], pids }) {
    const { Draft } = bibliograph.plugins.references;
    const changes = {};
    this.#fill(name, text, changes);
    const from = Draft.part(this.#item, `pid:${name}`);
    if (!Draft.equal(from, pids)) {
      changes[`pid:${name}`] = { from, to: pids };
    }
    if (Object.keys(changes).length) {
      this.fireDataEvent("edited", changes);
    }
  }

  /**
   * Gives a widget of the form an object ID
   *
   * @param {qx.ui.core.Widget} page
   * @param {qx.ui.core.Widget} widget
   * @param {string} id
   */
  #own(page, widget, id) {
    page.addOwnedQxObject(widget, id);
    this.#fields.push(widget);
  }

  /**
   * Shows the linked names in place of the fields
   *
   * @param {bibliograph.plugins.references.Draft.Item & {names: Record<string, string>}} item
   */
  #showLinks(item) {
    this.#holdings?.show(bibliograph.plugins.references.Holdings.read(item.statements));
    for (const [name, { field, linked }] of this.#names) {
      const pids = item.pids[name] ?? [];
      const printed = (field.getValue() ?? "").trim();
      linked.show(pids, item.names[name] || printed, printed);
      field.setVisibility(pids.length ? "excluded" : "visible");
    }
  }

  /**
   * Announces a change by the user
   *
   * @param {string} part
   */
  #edited(part) {
    const entry = this.#parts.get(part);
    const value = entry?.get();
    if (this.#filling || !entry || bibliograph.plugins.references.Draft.equal(value, entry.shown)) {
      return;
    }
    const from = entry.shown;
    entry.shown = value;
    entry.saving++;
    entry.widget.setValid?.(true);
    this.fireDataEvent("edited", { [part]: { from, to: value } });
  }
}
