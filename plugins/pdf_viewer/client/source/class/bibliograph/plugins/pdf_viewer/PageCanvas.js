/** The picture of a page, which can be larger than what is visible. Dragging moves it. */
@qx.decorator.Class({
  events: {
    /** The user turns the wheel with the key for zoom. The data is `{steps, x, y}`, with the place in the visible part */
    zoom: "qx.event.type.Data",

    /** The size of the visible part has changed */
    resizeView: "qx.event.type.Event"
  }
})
class PageCanvas extends qx.ui.core.Widget {
  /** @type {HTMLDivElement} */
  #view;

  /** @type {HTMLCanvasElement} */
  #canvas;

  constructor() {
    super();
    this.set({ focusable: true, backgroundColor: "background-application", minHeight: 50 });
    this.#view = document.createElement("div");
    Object.assign(this.#view.style, { position: "absolute", inset: "0", overflow: "auto", display: "flex", cursor: "grab" });
    this.#canvas = document.createElement("canvas");
    // Automatic margins keep a small page in the middle, and a large one can be scrolled to all its edges
    Object.assign(this.#canvas.style, { flex: "none", margin: "auto", background: "white", display: "none" });
    this.#view.append(this.#canvas);
    this.#listen();
    this.addListenerOnce("appear", () => this.getContentElement().getDomElement().append(this.#view));
    this.addListener("resize", () => this.fireEvent("resizeView"));
  }

  /**
   * Moves the page with the pointer, and announces the wheel. Touch screens scroll by themselves.
   */
  #listen() {
    const view = this.#view;
    let start = null;
    view.addEventListener("pointerdown", event => {
      // The scroll bars belong to the view, not to the page
      if (event.button === 0 && event.pointerType !== "touch" && event.target === this.#canvas) {
        start = { x: event.clientX + view.scrollLeft, y: event.clientY + view.scrollTop };
        view.setPointerCapture(event.pointerId);
        view.style.cursor = "grabbing";
      }
    });
    view.addEventListener("pointermove", event => {
      if (start) {
        view.scrollLeft = start.x - event.clientX;
        view.scrollTop = start.y - event.clientY;
      }
    });
    const end = () => {
      start = null;
      view.style.cursor = "grab";
    };
    ["pointerup", "pointercancel", "lostpointercapture"].forEach(type => view.addEventListener(type, end));
    view.addEventListener(
      "wheel",
      event => {
        // Browsers also report the gesture for zoom on a touchpad in this way
        if (event.ctrlKey || event.metaKey) {
          event.preventDefault();
          const { left, top } = view.getBoundingClientRect();
          this.fireDataEvent("zoom", { steps: -event.deltaY / 100, x: event.clientX - left, y: event.clientY - top });
        }
      },
      { passive: false }
    );
  }

  /** @returns {{width: number, height: number}} the visible part, without the space of scroll bars */
  getViewSize() {
    const { width, height } = this.getBounds() ?? { width: 0, height: 0 };
    return { width, height };
  }

  /** @returns {number} pixels of the screen for each pixel in CSS */
  getDensity() {
    return this.#view.ownerDocument.defaultView?.devicePixelRatio ?? 1;
  }

  /** @returns {boolean} whether it is in a browser window of its own */
  isInOtherWindow() {
    return this.#view.ownerDocument !== document;
  }

  /**
   * Changes the size at once. The picture is only stretched until the new one is drawn.
   *
   * @param {{width: number, height: number}} size
   * @param {{x: number, y: number}} [fixed] place in the visible part that stays where it is
   */
  setPageSize({ width, height }, fixed = { x: this.#view.clientWidth / 2, y: 0 }) {
    const [view, canvas] = [this.#view, this.#canvas];
    const before = canvas.getBoundingClientRect();
    const place = view.getBoundingClientRect();
    const [x, y] = [place.left + fixed.x - before.left, place.top + fixed.y - before.top];
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    if (before.width && before.height) {
      const after = canvas.getBoundingClientRect();
      view.scrollLeft += after.left + (x * width) / before.width - (place.left + fixed.x);
      view.scrollTop += after.top + (y * height) / before.height - (place.top + fixed.y);
    }
  }

  /**
   * @param {HTMLCanvasElement|null} picture null: nothing is shown
   */
  show(picture) {
    this.#canvas.style.display = picture ? "block" : "none";
    if (picture) {
      this.#canvas.width = picture.width;
      this.#canvas.height = picture.height;
      this.#canvas.getContext("2d").drawImage(picture, 0, 0);
    }
  }

  /** Goes to the beginning of the page */
  scrollToStart() {
    this.#view.scrollTop = 0;
  }
}
