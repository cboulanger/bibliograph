/**
 * The tags of an item as badges, with a field to add others. Changes are announced at once.
 *
 * Object IDs: `tag-<number>` for each badge, see {@link bibliograph.plugins.references.TagBadge}, and `add` for the field
 */
@qx.decorator.Class({
  events: { edited: "qx.event.type.Event" },
  include: [qx.locale.MTranslation]
})
class TagsField extends qx.ui.container.Composite {
  /** @type {string[]} */
  #tags = [];

  #editable;

  #badges = new qx.ui.container.Composite(new qx.ui.layout.Flow(4, 4));

  /**
   * @param {boolean} editable
   */
  constructor(editable) {
    super(new qx.ui.layout.VBox(6));
    this.#editable = editable;
    // The layout does not make badges narrower by itself
    this.#badges.addListener("resize", () => this.#limitWidth());
    this.add(this.#badges);
    this.add(this.getQxObject("add"));
    this.getQxObject("add").setVisibility(editable ? "visible" : "excluded");
    this.#showBadges();
  }

  /** @returns {qx.ui.form.TextField} adds a tag when the user presses Enter or leaves the field */
  @qx.decorator.Object("add")
  addField() {
    const field = new qx.ui.form.TextField().set({ placeholder: this.tr("Add tag") });
    field.addListener("changeValue", event => {
      const tag = (event.getData() ?? "").trim();
      if (tag) {
        field.setValue("");
        this.#change([...new Set([...this.#tags, tag])]);
      }
    });
    return field;
  }

  /** @returns {string[]} */
  getTags() {
    return [...this.#tags];
  }

  /**
   * Shows other tags. What the user is typing stays.
   *
   * @param {string[]} tags
   */
  setTags(tags) {
    // Creating the badges again would take away the focus
    if (!bibliograph.plugins.references.Draft.equal(tags, this.#tags)) {
      this.#tags = [...tags];
      this.#showBadges();
    }
  }

  /** Removes what the user has typed without adding it */
  clearInput() {
    this.getQxObject("add").setValue("");
  }

  /**
   * @param {boolean} valid whether the tags could be saved
   */
  setValid(valid) {
    this.getQxObject("add").setValid(valid);
  }

  /**
   * Shows tags that the user has changed, and tells about it
   *
   * @param {string[]} tags
   */
  #change(tags) {
    if (tags.length !== this.#tags.length) {
      this.setTags(tags);
      this.fireEvent("edited");
    }
  }

  /** Creates the badges again */
  #showBadges() {
    this.#badges.removeAll().forEach(badge => {
      this.removeOwnedQxObject(badge);
      badge.destroy();
    });
    this.#tags.forEach((tag, index) => {
      const badge = new bibliograph.plugins.references.TagBadge(tag, this.#editable);
      if (this.#editable) {
        badge.getQxObject("remove").addListener("execute", () => this.#remove(index));
      }
      this.addOwnedQxObject(badge, `tag-${index}`);
      this.#badges.add(badge);
    });
    this.#badges.setVisibility(this.#tags.length ? "visible" : "excluded");
    this.#limitWidth();
  }

  /**
   * Deletes a tag. The focus goes to the next one, so that the keyboard can be used for several.
   *
   * @param {number} index
   */
  #remove(index) {
    this.#change(this.#tags.filter((_, other) => other !== index));
    const next = Math.min(index, this.#tags.length - 1);
    (next < 0 ? this.getQxObject("add") : this.getQxObject(`tag-${next}`).getQxObject("remove")).focus();
  }

  /** Makes no badge wider than the field */
  #limitWidth() {
    const width = this.#badges.getBounds()?.width;
    if (width) {
      this.#badges.getChildren().forEach(badge => badge.setMaxWidth(width));
    }
  }
}
