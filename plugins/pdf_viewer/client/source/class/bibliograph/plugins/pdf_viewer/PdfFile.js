/* global URL */
/**
 * A PDF file, read with PDF.js. Knows nothing about widgets.
 *
 * PDF.js is loaded when it is needed for the first time.
 *
 * @ignore(URL)
 * @asset(bibliograph/plugins/pdf_viewer/pdfjs/*)
 */
@qx.decorator.Class()
class PdfFile {
  static #DIRECTORY = "bibliograph/plugins/pdf_viewer/pdfjs/";

  /** @type {Promise<object>|null} the module PDF.js */
  static #library = null;

  #loading;
  #document;

  /** @type {{cancel: () => void}|null} the drawing that has not ended yet */
  #drawing = null;

  /**
   * @param {object} loading what `getDocument` of PDF.js returns
   * @param {object} document
   */
  constructor(loading, document) {
    this.#loading = loading;
    this.#document = document;
  }

  /**
   * @param {string} address
   * @param {AbortSignal} signal ends the loading
   * @returns {Promise<PdfFile>}
   * @throws {Error} `name` is `PasswordException` if the file is protected
   */
  static async open(address, signal) {
    PdfFile.#library ??= PdfFile.#load().catch(error => {
      PdfFile.#library = null;
      throw error;
    });
    const library = await PdfFile.#library;
    signal.throwIfAborted();
    const loading = library.getDocument({
      url: new URL(address, document.baseURI).href,
      cMapUrl: PdfFile.#url("cmaps/"),
      iccUrl: PdfFile.#url("iccs/"),
      standardFontDataUrl: PdfFile.#url("standard_fonts/"),
      wasmUrl: PdfFile.#url("wasm/"),
      disableWorkerRendering: true // Its file is not included
    });
    const stop = () => loading.destroy();
    signal.addEventListener("abort", stop);
    try {
      return new PdfFile(loading, await loading.promise);
    } finally {
      signal.removeEventListener("abort", stop);
    }
  }

  /** @returns {number} */
  get pages() {
    return this.#document.numPages;
  }

  /**
   * @param {number} number counted from 1
   * @returns {Promise<{width: number, height: number}>} size of the page in pixels, without zoom
   */
  async measure(number) {
    const page = await this.#document.getPage(number);
    const { width, height } = page.getViewport({ scale: PdfFile.#SCALE });
    return { width, height };
  }

  /** Pixels in CSS for each point of a PDF file */
  static #SCALE = 96 / 72;

  /**
   * Draws a page on a canvas of its own, so that the present picture stays until the new one is ready. A drawing that has not ended
   * is cancelled.
   *
   * @param {number} number counted from 1
   * @param {number} zoom 1 is the real size
   * @param {number} density pixels of the screen for each pixel in CSS
   * @param {boolean} inBackground whether the main window can be hidden while the page is drawn
   * @returns {Promise<HTMLCanvasElement|null>} null if it was cancelled
   */
  async draw(number, zoom, density, inBackground) {
    this.#drawing?.cancel();
    const turn = (this.#drawing = { cancel: () => (turn.isCancelled = true), isCancelled: false });
    const page = await this.#document.getPage(number);
    if (turn.isCancelled) {
      return null;
    }
    // Browsers cannot draw on a canvas of any size
    const { width, height } = page.getViewport({ scale: PdfFile.#SCALE * zoom });
    const limit = Math.min(density, Math.sqrt(PdfFile.#MAX_PIXELS / (width * height)));
    const viewport = page.getViewport({ scale: PdfFile.#SCALE * zoom * limit });
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.floor(viewport.width));
    canvas.height = Math.max(1, Math.floor(viewport.height));
    // For the screen, PDF.js draws in steps that a hidden window does not get
    const task = page.render({ canvas, viewport, intent: inBackground ? "print" : "display" });
    this.#drawing = task;
    try {
      await task.promise;
      return canvas;
    } catch (error) {
      if (error.name === "RenderingCancelledException") {
        return null;
      }
      throw error;
    } finally {
      if (this.#drawing === task) {
        this.#drawing = null;
      }
    }
  }

  static #MAX_PIXELS = 2 ** 25;

  /** Frees the memory */
  close() {
    this.#drawing?.cancel();
    this.#loading.destroy();
  }

  /** @returns {Promise<object>} */
  static async #load() {
    const library = await import(/* webpackIgnore: true */ PdfFile.#url("pdf.min.mjs"));
    library.GlobalWorkerOptions.workerSrc = PdfFile.#url("pdf.worker.min.mjs");
    return library;
  }

  /**
   * @param {string} path
   * @returns {string} complete address of a file of PDF.js
   */
  static #url(path) {
    const file = qx.util.ResourceManager.getInstance().toUri(`${PdfFile.#DIRECTORY}pdf.min.mjs`);
    return new URL(path, new URL(file, document.baseURI)).href;
  }
}
