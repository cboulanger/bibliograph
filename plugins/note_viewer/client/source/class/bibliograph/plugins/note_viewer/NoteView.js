/* global FileReader */
/**
 * Shows a note with its formatting. The HTML of a note can come from anywhere, so it is cleaned, and shown in a frame in which no
 * script can run and which loads nothing.
 *
 * @ignore(FileReader)
 *
 * @typedef {bibliograph.plugins.references.Child} Child
 */
@qx.decorator.Class()
class NoteView extends qx.ui.core.Widget {
  /** What the frame may do: open links in new tabs, and nothing else */
  static #SANDBOX = "allow-popups allow-popups-to-escape-sandbox";

  /** @type {Child|null} */
  #child = null;

  /** @type {string|null} the note that the frame shows, before cleaning */
  #shown = null;

  /** Counts the versions, because the pictures of an older one can arrive later */
  #version = 0;

  /** @type {string} */
  #observer;

  constructor() {
    super();
    qx.theme.manager.Color.getInstance().addListener("changeTheme", this.#repeat, this);
    // While something is dragged across the frame, for example the splitter, the frame would get the events
    const capture = win => ["pointerdown", "pointerup", "losecapture"].map(type => [win.document.body, type, () => this.#setActive(type !== "pointerdown"), this, true]);
    const listeners = new Map();
    this.#observer = qx.bom.WindowRegistry.observe(
      win => {
        listeners.set(win, capture(win));
        listeners.get(win).forEach(listener => qx.event.Registration.addListener(...listener));
      },
      win => {
        listeners.get(win)?.forEach(listener => qx.event.Registration.removeListener(...listener));
        listeners.delete(win);
      }
    );
  }

  /** @override */
  _createContentElement() {
    return new qx.html.Element("iframe", { border: "none" }, { sandbox: NoteView.#SANDBOX });
  }

  /**
   * Called for another note, and again when it has changed
   *
   * @param {Child} child
   */
  showChild(child) {
    const note = child.getNote();
    if (child !== this.#child || note !== this.#shown) {
      this.#child = child;
      this.#shown = note;
      this.#show();
    }
  }

  /** Shows the same note with the colors of another theme */
  #repeat() {
    if (this.#child) {
      this.#show();
    }
  }

  /**
   * @returns {Promise<void>}
   */
  async #show() {
    const { NoteHtml, NoteStyle } = bibliograph.plugins.note_viewer;
    const version = ++this.#version;
    const child = this.#child;
    const body = NoteHtml.clean(this.#shown);
    const update = () => this.getContentElement().setAttribute("srcdoc", NoteHtml.page(body, NoteStyle.create()));
    update();
    const pictures = NoteHtml.pictures(body);
    if (pictures.length) {
      // The frame has no session, so it cannot load them itself
      await Promise.all(pictures.map(async ({ key, show }) => show(await NoteView.#load(child, key))));
      if (version === this.#version && !this.isDisposed()) {
        update();
      }
    }
  }

  /**
   * @param {Child} child
   * @param {string} key attachment with a picture
   * @returns {Promise<string|null>} the picture as a `data:` address, or null if it cannot be shown
   */
  static async #load(child, key) {
    try {
      const response = await window.fetch(await child.getFileAddress(key));
      const picture = await response.blob();
      if (!response.ok || !/^image\/(png|jpeg|gif|webp)$/.test(picture.type)) {
        return null;
      }
      return await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.addEventListener("load", () => resolve(reader.result));
        reader.addEventListener("error", () => reject(reader.error));
        reader.readAsDataURL(picture);
      });
    } catch {
      return null;
    }
  }

  /**
   * @param {boolean} active whether the frame receives events of the pointer
   */
  #setActive(active) {
    if (!this.isDisposed()) {
      this.getContentElement().setStyle("pointerEvents", active ? null : "none");
    }
  }

  /** @override */
  destruct() {
    qx.theme.manager.Color.getInstance().removeListener("changeTheme", this.#repeat, this);
    qx.bom.WindowRegistry.unobserve(this.#observer);
  }
}
