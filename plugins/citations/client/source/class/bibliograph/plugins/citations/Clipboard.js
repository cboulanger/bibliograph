/* global Blob */
/**
 * Copies bibliographies, for programs with formatted text and for those that know only plain text.
 *
 * @ignore(Blob)
 */
@qx.decorator.Class({ type: "static" })
class Clipboard {
  /**
   * @param {bibliograph.plugins.citations.Window.Entry[]} entries
   * @param {"bibliography"|"references"} part
   * @returns {{html: string, text: string}}
   */
  static format(entries, part) {
    const [html, text] = part === "bibliography" ? ["html", "text"] : ["citation_html", "citation_text"];
    return {
      html: entries.map(entry => `<p style="margin: 0 0 0.6em 0">${entry[html]}</p>`).join(""),
      text: entries.map(entry => entry[text]).join("\n")
    };
  }

  /**
   * Call it at once after the click, also if the content is not there yet, because browsers allow it only then.
   *
   * @param {Window} browserWindow the one with the focus
   * @param {{html: string, text: string}|Promise<{html: string, text: string}>} content
   * @returns {Promise<void>}
   * @throws {Error} if the content cannot be loaded, or if the browser does not allow it
   */
  static async copy(browserWindow, content) {
    const { document, navigator, ClipboardItem } = browserWindow;
    if (navigator.clipboard?.write) {
      const blob = async (type, key) => new Blob([(await content)[key]], { type });
      const item = new ClipboardItem({ "text/html": blob("text/html", "html"), "text/plain": blob("text/plain", "text") });
      const written = navigator.clipboard.write([item]);
      written.catch(() => {});
      // Its error tells more than that of the clipboard
      await content;
      await written;
      return;
    }
    // Browsers offer the clipboard only for addresses with HTTPS
    const { html, text } = await content;
    const fill = event => {
      event.preventDefault();
      event.clipboardData.setData("text/html", html);
      event.clipboardData.setData("text/plain", text);
    };
    document.addEventListener("copy", fill, { capture: true, once: true });
    const done = document.execCommand("copy");
    document.removeEventListener("copy", fill, { capture: true });
    if (!done) {
      throw new Error(qx.locale.Manager.tr("The browser does not allow this. Please select the text and copy it.").toString());
    }
  }
}
