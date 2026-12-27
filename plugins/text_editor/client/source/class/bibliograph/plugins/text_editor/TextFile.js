/* global TextDecoder, TextEncoder */
/**
 * Turns the content of text files into text and back. Knows nothing about widgets.
 *
 * @ignore(TextDecoder)
 * @ignore(TextEncoder)
 *
 * @typedef {{lineEnd: "\n"|"\r\n"|"\r", hasMark: boolean}} Format how the text is written in the file. `hasMark`: it starts
 *   with the mark for UTF-8 that some programs for Windows write
 * @typedef {{text: string, format: Format|null}} Content `text` has `\n` at the end of each line. Without a format, the file
 *   can only be read
 */
@qx.decorator.Class()
class TextFile {
  /** Files with these endings contain plain text. Web pages are missing, because Zotero can pack them together with images */
  static #ENDINGS = new Set(
    "txt text log md markdown csv tsv json jsonl xml yaml yml toml ini bib ris tex srt vtt".split(" ")
  );

  static #MARK = "\ufeff";

  /**
   * @param {string} name of a file
   * @returns {boolean} whether it contains plain text
   */
  static isText(name) {
    const point = name.lastIndexOf(".");
    return point >= 0 && TextFile.#ENDINGS.has(name.slice(point + 1).toLowerCase());
  }

  /**
   * Only UTF-8 can be written again. Others are shown with the encoding that is most likely, but this can be wrong, and saving
   * would then destroy letters.
   *
   * @param {ArrayBuffer} bytes
   * @returns {Content|null} null if this is no text
   */
  static decode(bytes) {
    const { utf16, encoding } = TextFile.#guess(new Uint8Array(bytes));
    if (utf16) {
      return { text: TextFile.#normalize(new TextDecoder(encoding).decode(bytes)), format: null };
    }
    let text;
    let isExact = true;
    try {
      text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
    } catch {
      text = new TextDecoder("windows-1252").decode(bytes);
      isExact = false;
    }
    if (text.includes("\0")) {
      return null;
    }
    const hasMark = isExact && text.startsWith(TextFile.#MARK);
    const content = hasMark ? text.slice(1) : text;
    return { text: TextFile.#normalize(content), format: isExact ? { lineEnd: TextFile.#lineEnd(content), hasMark } : null };
  }

  /**
   * @param {string} text
   * @param {Format} format
   * @returns {Uint8Array}
   */
  static encode(text, { lineEnd, hasMark }) {
    return new TextEncoder().encode((hasMark ? TextFile.#MARK : "") + TextFile.#normalize(text).replaceAll("\n", lineEnd));
  }

  /**
   * @param {Uint8Array} bytes
   * @returns {{utf16: boolean, encoding: string}}
   */
  static #guess([first, second]) {
    const isLittle = first === 0xff && second === 0xfe;
    return { utf16: isLittle || (first === 0xfe && second === 0xff), encoding: isLittle ? "utf-16le" : "utf-16be" };
  }

  /**
   * @param {string} text
   * @returns {string} with `\n` at the end of each line, as in text fields of browsers
   */
  static #normalize(text) {
    return text.replaceAll("\r\n", "\n").replaceAll("\r", "\n");
  }

  /**
   * @param {string} text
   * @returns {"\n"|"\r\n"|"\r"} what most lines end with
   */
  static #lineEnd(text) {
    const count = end => text.split(end).length - 1;
    const both = count("\r\n");
    const [unix, old] = [count("\n") - both, count("\r") - both];
    if (both > unix && both >= old) {
      return "\r\n";
    }
    return old > unix ? "\r" : "\n";
  }
}
