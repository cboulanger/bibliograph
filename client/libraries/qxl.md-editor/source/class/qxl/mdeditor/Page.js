/* global DOMParser, NodeFilter */
/**
 * Shows a text such as a README or a page of a manual, in HTML that was made from Markdown, for example by
 * {@link qxl.mdeditor.Html}. The HTML must not contain scripts, because it is not cleaned here.
 *
 * Headings with the attribute `data-anchor` can be reached with {@link #scrollToAnchor}. Quotations with the attribute
 * `data-note` ("note", "tip", "important", "warning" or "caution") are shown as boxes.
 *
 * It fits a light and a dark theme, and works in a detached window too.
 *
 * @ignore(DOMParser)
 * @ignore(NodeFilter)
 */
qx.Class.define("qxl.mdeditor.Page", {
  extend: qx.ui.embed.Html,

  construct() {
    super();
    this.set({ overflowY: "auto", overflowX: "hidden", textColor: "text", nativeContextMenu: true });
    this.addListener("click", this.__onClick, this);
    // When an image arrives, the browser would scroll too, and nobody could tell this from the user
    this.getContentElement().setStyle("overflowAnchor", "none");
    this.getContentElement().addListener("scroll", this.__onScroll, this);
    // The browser forgets the position when the element moves to another window, or is hidden
    this.addListener("appear", this.restoreScrollTop, this);
    this.addListener("resize", this.restoreScrollTop, this);
  },

  events: {
    /** The user has clicked a link. The data are its element. `preventDefault` keeps the browser from following it */
    openLink: "qx.event.type.Data",

    /** The user has scrolled to another section. The data are the anchor of its heading, or null before the first one */
    changeSection: "qx.event.type.Data"
  },

  statics: {
    /** The rules are part of the content, so they also apply in a detached window. The colors are half transparent, or fit both themes */
    STYLE: `
      .qxl-page { max-width: 46rem; line-height: 1.5; overflow-wrap: break-word; }
      .qxl-page > :first-child { margin-top: 0; }
      .qxl-page h1, .qxl-page h2, .qxl-page h3, .qxl-page h4 { margin: 1.25em 0 0.5em; line-height: 1.25; }
      .qxl-page h1 { font-size: 1.5em; }
      .qxl-page h2 { font-size: 1.25em; }
      .qxl-page h3 { font-size: 1.1em; }
      .qxl-page p, .qxl-page ul, .qxl-page ol { margin: 0.75em 0; }
      .qxl-page ul, .qxl-page ol { padding-left: 1.75em; }
      .qxl-page ul { list-style: disc; }
      .qxl-page ol { list-style: decimal; }
      .qxl-page li { margin: 0.25em 0; }
      .qxl-page a { color: inherit; text-decoration: underline; cursor: pointer; }
      .qxl-page code { font-family: monospace; }
      .qxl-page pre { overflow-x: auto; padding: 0.75em; border: 1px solid #8886; border-radius: 6px; }
      .qxl-page table { border-collapse: collapse; }
      .qxl-page th, .qxl-page td { padding: 0.3em 0.6em; border: 1px solid #8886; text-align: left; vertical-align: top; }
      .qxl-page img { max-width: 100%; height: auto; border: 1px solid #8886; border-radius: 6px; }
      .qxl-page blockquote { margin: 1em 0; padding: 0.1em 1em; border-left: 4px solid #8888; }
      .qxl-page blockquote[data-note] { background: #8882; border-radius: 0 6px 6px 0; }
      .qxl-page blockquote[data-note="note"] { border-left-color: #3b82f6; }
      .qxl-page blockquote[data-note="tip"] { border-left-color: #22a35a; }
      .qxl-page blockquote[data-note="important"] { border-left-color: #8b5cf6; }
      .qxl-page blockquote[data-note="warning"] { border-left-color: #d99a0b; }
      .qxl-page blockquote[data-note="caution"] { border-left-color: #dc4545; }
      .qxl-page mark { color: inherit; background: #f5c51866; border-radius: 2px; }
    `,

    /**
     * Splits a text at the words that begin with one of the given words, whatever their case and accents are
     *
     * @param text {String}
     * @param words {String[]} in small letters and without accents
     * @return {Map[]} the parts, as `{text, isMatch}`
     */
    split(text, words) {
      const parts = [];
      let end = 0;
      const add = (from, to, isMatch) => to > from && parts.push({ text: text.slice(from, to), isMatch });
      for (const { 0: word, index } of text.matchAll(/[\p{L}\p{N}\p{M}]+/gu)) {
        const plain = this.__fold(word);
        const longest = Math.max(0, ...words.filter(each => each && plain.startsWith(each)).map(({ length }) => length));
        if (longest) {
          // The original can be longer than the word without accents
          let length = 1;
          while (length < word.length && this.__fold(word.slice(0, length)).length < longest) {
            length++;
          }
          while (length < word.length && /\p{M}/u.test(word[length])) {
            length++;
          }
          add(end, index, false);
          add(index, index + length, true);
          end = index + length;
        }
      }
      add(end, text.length, false);
      return parts;
    },

    /**
     * @param text {String}
     * @return {String} small letters without accents
     */
    __fold(text) {
      return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
    }
  },

  members: {
    /** @type {Integer} */
    __scrollTop: 0,

    /** @type {String?} */
    __section: null,

    /** @type {String?} anchor to scroll to as soon as the page is visible */
    __waiting: null,

    /** @type {Function?} scrolls to the same place again, until the user scrolls. Images change the heights when they arrive */
    __repeat: null,

    /** @type {Integer} position after the program has scrolled */
    __reached: 0,

    /**
     * Shows a text from its beginning
     *
     * @param html {String}
     * @param words {String[]?} words to highlight, in small letters and without accents
     */
    showContent(html, words = []) {
      const { body } = new DOMParser().parseFromString(html, "text/html");
      this._prepare(body);
      if (words.length) {
        this.__highlight(body, words);
      }
      this.__scrollTop = 0;
      this.__section = null;
      this.__waiting = null;
      this.__repeat = null;
      this.setHtml(`<style>${qxl.mdeditor.Page.STYLE}</style><div class="qxl-page">${body.innerHTML}</div>`);
      this.restoreScrollTop();
      this.getContentElement()
        .getDomElement()
        ?.querySelectorAll("img")
        .forEach(image => image.addEventListener("load", () => this.__onImage()));
    },

    /**
     * Subclasses can change the content before it is shown
     *
     * @param body {Element}
     */
    _prepare(body) {},

    /**
     * Scrolls to a heading, or to the beginning if there is no such heading
     *
     * @param anchor {String}
     */
    scrollToAnchor(anchor) {
      const element = this.getContentElement().getDomElement();
      if (!element?.clientHeight) {
        this.__waiting = anchor;
        return;
      }
      this.__waiting = null;
      const heading = this.__getHeadings().find(({ dataset }) => dataset.anchor === anchor);
      this.setScrollTop(heading ? this.__getTop(heading) - 8 : 0);
      this.__repeat = () => this.scrollToAnchor(anchor);
    },

    /**
     * @return {Integer}
     */
    getScrollTop() {
      return this.__scrollTop;
    },

    /**
     * @param value {Integer}
     */
    setScrollTop(value) {
      this.__scrollTop = Math.max(0, Math.round(value));
      this.__repeat = () => this.setScrollTop(value);
      this.restoreScrollTop();
    },

    /** Returns to the position that the browser has forgotten. Call it when the widget has moved to another window */
    restoreScrollTop() {
      qx.html.Element.flush();
      const element = this.getContentElement().getDomElement();
      if (this.__waiting !== null && element?.clientHeight) {
        this.scrollToAnchor(this.__waiting);
      } else if (element) {
        element.scrollTop = this.__scrollTop;
        this.__reached = element.scrollTop;
      }
    },

    /** An image has got its size, for the first time or in another window */
    __onImage() {
      if (this.isDisposed()) {
        return;
      }
      if (this.__repeat) {
        this.__repeat();
      } else {
        this.restoreScrollTop();
      }
    },

    /** Remembers the position */
    __onScroll() {
      const element = this.getContentElement().getDomElement();
      if (!element?.clientHeight) {
        return;
      }
      if (Math.abs(element.scrollTop - this.__reached) > 1) {
        // It was the user. Otherwise the wanted position stays, which may not be reached before all images are there
        this.__repeat = null;
        this.__scrollTop = this.__reached = element.scrollTop;
      }
      const isAtEnd = element.scrollTop > 0 && element.scrollTop + element.clientHeight >= element.scrollHeight - 2;
      // A short last section never reaches the upper edge
      const limit = element.scrollTop + (isAtEnd ? element.clientHeight : 40);
      const section = this.__getHeadings().filter(heading => this.__getTop(heading) <= limit).pop()?.dataset.anchor ?? null;
      if (section !== this.__section) {
        this.__section = section;
        this.fireDataEvent("changeSection", section);
      }
    },

    /**
     * @return {Element[]}
     */
    __getHeadings() {
      return [...(this.getContentElement().getDomElement()?.querySelectorAll("[data-anchor]") ?? [])];
    },

    /**
     * @param heading {Element}
     * @return {Number} its position in the content
     */
    __getTop(heading) {
      const element = this.getContentElement().getDomElement();
      return heading.getBoundingClientRect().top - element.getBoundingClientRect().top + element.scrollTop;
    },

    /**
     * @param event {qx.event.type.Pointer}
     */
    __onClick(event) {
      const link = event.getOriginalTarget()?.closest?.("a");
      if (link && !this.fireDataEvent("openLink", link, null, true)) {
        event.preventDefault();
      }
    },

    /**
     * @param body {Element}
     * @param words {String[]}
     */
    __highlight(body, words) {
      const texts = [];
      const walker = body.ownerDocument.createTreeWalker(body, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        texts.push(walker.currentNode);
      }
      for (const node of texts) {
        const parts = qxl.mdeditor.Page.split(node.data, words);
        if (parts.some(({ isMatch }) => isMatch)) {
          node.replaceWith(
            ...parts.map(({ text, isMatch }) => {
              const element = body.ownerDocument.createElement("mark");
              element.textContent = text;
              return isMatch ? element : text;
            })
          );
        }
      }
    }
  }
});
