/**
 * The card of the tour: the present task, or what came out of it. It never takes the focus, because the user is working
 * elsewhere.
 *
 * Object IDs: `chapter`, `number`, `quit`, `title`, `text`, `main`, `other`. What the two buttons at the lower edge do depends
 * on what the card shows.
 */
@qx.define.Class({
  events: {
    /** The user wants to quit the tour, or to close a message */
    quit: "qx.event.type.Event",

    /** The user has chosen something. The data is the ID of the choice */
    choose: "qx.event.type.Data"
  },
  include: [qx.locale.MTranslation]
})
class Card extends qx.ui.container.Composite {
  static WIDTH = 330;

  /** Above windows and what they block, and below menus */
  static Z_INDEX = 5e5;

  /** @type {{main: string|null, other: string|null}} IDs of the choices */
  #choices = { main: null, other: null };

  constructor() {
    super(new qx.ui.layout.VBox(8));
    this.set({
      width: Card.WIDTH,
      padding: [6, 14, 12, 14],
      backgroundColor: "background",
      decorator: new qx.ui.decoration.Decorator().set({
        width: 1,
        color: "primary",
        radius: 8,
        shadowVerticalLength: 6,
        shadowBlurRadius: 24,
        shadowColor: "shadow-strong"
      }),
      zIndex: Card.Z_INDEX,
      // A window that is open stays active, and a field keeps the focus
      keepFocus: true,
      keepActive: true,
      visibility: "excluded"
    });
    this.setAriaLabel(this.tr("Guided tour"));
    const header = new qx.ui.container.Composite(new qx.ui.layout.HBox(8).set({ alignY: "middle" }));
    header.add(this.getQxObject("chapter"), { flex: 1 });
    header.add(this.getQxObject("number"));
    header.add(this.getQxObject("quit"));
    this.add(header);
    const row = new qx.ui.container.Composite(new qx.ui.layout.HBox(8));
    row.add(this.getQxObject("tick"));
    const texts = new qx.ui.container.Composite(new qx.ui.layout.VBox(4));
    texts.add(this.getQxObject("title"));
    texts.add(this.getQxObject("text"));
    texts.getContentElement().setAttribute("aria-live", "polite");
    row.add(texts, { flex: 1 });
    this.add(row);
    this.add(this.getQxObject("buttons"));
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  chapter() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted", allowGrowX: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  number() {
    return new qx.ui.basic.Label().set({ textColor: "text-muted" });
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  quit() {
    const button = new qx.ui.form.Button(null, "@BootstrapIcons/x-lg/14").set({
      appearance: "flat-button",
      padding: 5,
      marginRight: -8,
      toolTipText: this.tr("Quit the tour"),
      keepFocus: true
    });
    button.setAriaLabel(this.tr("Quit the tour"));
    button.addListener("execute", () => this.fireEvent("quit"));
    return button;
  }

  /** @returns {qx.ui.basic.Image} */
  @qx.define.Object()
  tick() {
    return new qx.ui.basic.Image("@BootstrapIcons/check-circle-fill/16").set({ textColor: "primary", marginTop: 2, visibility: "excluded" });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  title() {
    return new qx.ui.basic.Label().set({ rich: true, font: "bold", allowGrowX: true });
  }

  /** @returns {qx.ui.basic.Label} */
  @qx.define.Object()
  text() {
    return new qx.ui.basic.Label().set({ rich: true, allowGrowX: true });
  }

  /** @returns {qx.ui.container.Composite} */
  @qx.define.Object()
  buttons() {
    const buttons = new qx.ui.container.Composite(new qx.ui.layout.HBox(6).set({ alignY: "middle" })).set({ marginTop: 4 });
    ["main", "other"].forEach(id => buttons.add(this.getQxObject(id)));
    return buttons;
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  main() {
    return this.#createButton("main");
  }

  /** @returns {qx.ui.form.Button} */
  @qx.define.Object()
  other() {
    return this.#createButton("other").set({ appearance: "flat-button", textColor: "link" });
  }

  /**
   * @param {object} content all texts are plain text
   * @param {string} [content.chapter]
   * @param {string} [content.number]
   * @param {boolean} [content.hasTick] whether something is done
   * @param {string} [content.title]
   * @param {string} [content.text]
   * @param {{id: string, label: string, isPrimary?: boolean}|null} [content.main]
   * @param {{id: string, label: string}|null} [content.other]
   */
  showContent({ chapter = "", number = "", hasTick = false, title = "", text = "", main = null, other = null }) {
    this.getQxObject("chapter").setValue(chapter);
    this.getQxObject("number").setValue(number);
    this.getQxObject("tick").setVisibility(hasTick ? "visible" : "excluded");
    Object.entries({ title, text }).forEach(([id, value]) => {
      // Rich text wraps, but this is plain text
      const label = this.getQxObject(id);
      label.setValue(qx.bom.String.escape(String(value)));
      label.setVisibility(value ? "visible" : "excluded");
    });
    this.#choices = { main: main?.id ?? null, other: other?.id ?? null };
    Object.entries({ main, other }).forEach(([id, choice]) => {
      const button = this.getQxObject(id);
      button.setVisibility(choice ? "visible" : "excluded");
      button.setLabel(choice?.label ?? null);
    });
    this.getQxObject("main").setAppearance(main?.isPrimary ? "primary-button" : "button");
    this.getQxObject("buttons").setVisibility(main || other ? "visible" : "excluded");
  }

  /** @returns {string|null} ID of the choice that the first button offers */
  getMainChoice() {
    return this.#choices.main;
  }

  /**
   * @param {"main"|"other"} id
   * @returns {qx.ui.form.Button}
   */
  #createButton(id) {
    const button = new qx.ui.form.Button().set({ keepFocus: true });
    button.addListener("execute", () => this.fireDataEvent("choose", this.#choices[id]));
    return button;
  }
}
