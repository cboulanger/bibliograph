/* global DOMParser, markdownit, TurndownService */
/**
 * Turns Markdown into HTML and back, with `markdown-it` and `turndown`.
 *
 * It knows the parts of Markdown that survive both ways: paragraphs, line breaks, headings, bold, italic, struck out, links, images,
 * lists, quotes, code and lines. A single line break stays one. There are no tables, and HTML in Markdown is only text.
 *
 * @ignore(DOMParser)
 * @ignore(markdownit)
 * @ignore(TurndownService)
 */
qx.Class.define("qxl.mdeditor.Html", {
  type: "static",

  statics: {
    __writer: null,
    __reader: null,

    /** Elements that mean the same */
    __NAMES: { B: "strong", I: "em", DEL: "s", STRIKE: "s" },

    /** Elements around which spaces mean nothing */
    __BLOCKS: ["P", "DIV", "H1", "H2", "H3", "H4", "H5", "H6", "UL", "OL", "LI", "BLOCKQUOTE", "PRE", "HR", "BR", "BODY"],

    /**
     * @param markdown {String}
     * @return {String} HTML without scripts: HTML in the text is escaped, and links with dangerous addresses stay text
     */
    fromMarkdown(markdown) {
      this.__writer ??= markdownit({ html: false, breaks: true, linkify: false, typographer: false }).disable("table");
      return this.__writer.render(markdown);
    },

    /**
     * The same for showing it in an application: links open a new tab, instead of leaving the application, and have the color of the
     * text, because the browser's blue cannot be read on a dark background
     *
     * @param markdown {String}
     * @return {String}
     */
    toPreview(markdown) {
      const { body } = new DOMParser().parseFromString(this.fromMarkdown(markdown), "text/html");
      body.querySelectorAll("a").forEach(link => {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.style.color = "inherit";
      });
      return body.innerHTML;
    },

    /**
     * @param html {String}
     * @return {String} Markdown. What it cannot express is lost, see `isLossless`
     */
    toMarkdown(html) {
      this.__reader ??= this.__createReader();
      return this.__reader.turndown(html);
    },

    /**
     * Whether Markdown can express everything in a text
     *
     * @param html {String}
     * @return {Boolean}
     */
    isLossless(html) {
      return this.__describe(html) === this.__describe(this.fromMarkdown(this.toMarkdown(html)));
    },

    /**
     * @return {TurndownService}
     */
    __createReader() {
      const reader = new TurndownService({ headingStyle: "atx", hr: "---", bulletListMarker: "-", codeBlockStyle: "fenced", emDelimiter: "*", br: "" });
      reader.addRule("struck", { filter: ["s", "del", "strike"], replacement: content => (content.trim() ? `~~${content}~~` : content) });
      // One space after the mark, as people and the buttons of the editor write it, not three
      reader.addRule("entry", {
        filter: "li",
        replacement: (content, node) => {
          const list = node.parentNode;
          const start = parseInt(list.getAttribute("start") ?? "1", 10);
          const mark = list.nodeName === "OL" ? `${start + [...list.children].indexOf(node)}. ` : "- ";
          const text = content.replace(/^\n+|\n+$/g, "").replace(/\n(?!\n|$)/g, `\n${" ".repeat(mark.length)}`);
          return `${mark}${text}${node.nextSibling ? "\n" : ""}`;
        }
      });
      // Without the element `code` too, as Zotero writes it
      reader.addRule("block", {
        filter: node => node.nodeName === "PRE",
        replacement: (_, node) => {
          const text = node.textContent.replace(/\n$/, "");
          const longest = Math.max(2, ...(text.match(/`+/g) ?? []).map(({ length }) => length));
          const fence = "`".repeat(longest + 1);
          const language = /^language-([\w+-]+)$/.exec(node.firstElementChild?.className ?? "")?.[1] ?? "";
          return `\n\n${fence}${language}\n${text}\n${fence}\n\n`;
        }
      });
      const escape = reader.escape.bind(reader);
      // Otherwise "&amp;" in the text would become "&", and a pair of tildes a mark
      reader.escape = text => escape(text).replace(/&(?=[a-z#])/gi, "\\&").replace(/~~/g, "\\~\\~");
      return reader;
    },

    /**
     * Describes the content in a way that is the same for texts with the same meaning
     *
     * @param html {String}
     * @return {String}
     */
    __describe(html) {
      const { body } = new DOMParser().parseFromString(html, "text/html");
      return this.__describeNode(body, false);
    },

    /**
     * @param node {Node}
     * @param isCode {Boolean} whether spaces matter
     * @return {String}
     */
    __describeNode(node, isCode) {
      const parts = [];
      const isBlock = each => each?.nodeType === 1 && this.__BLOCKS.includes(each.nodeName);
      const nodes = [...node.childNodes].filter(({ nodeType }) => nodeType === 1 || nodeType === 3);
      nodes.forEach((child, index) => {
        if (child.nodeType === 3) {
          let text = isCode ? child.data : child.data.replace(/[ \t\r\n]+/g, " ");
          if (!isCode && (index ? isBlock(nodes[index - 1]) : isBlock(node))) {
            text = text.trimStart();
          }
          if (!isCode && (index < nodes.length - 1 ? isBlock(nodes[index + 1]) : isBlock(node))) {
            text = text.trimEnd();
          }
          parts.push(text.replace(/[\\<>]/g, "\\$&"));
          return;
        }
        const inner = this.__describeNode(child, isCode || child.nodeName === "PRE");
        const isEmpty = child.nodeName === "P" && !inner.trim();
        // Paragraphs in lists, and the element `code` in `pre`, are only another way to write the same
        const isNothing =
          (child.nodeName === "P" && node.nodeName === "LI") ||
          (child.nodeName === "CODE" && node.nodeName === "PRE") ||
          (child.nodeName === "DIV" && node.nodeName === "BODY" && !this.__describeAttributes(child));
        if (!isEmpty) {
          parts.push(isNothing ? inner : `<${this.__NAMES[child.nodeName] ?? child.nodeName.toLowerCase()}${this.__describeAttributes(child)}>${inner}</>`);
        }
      });
      const result = parts.join("");
      return node.nodeName === "PRE" ? result.replace(/\n$/, "") : result;
    },

    /**
     * @param element {Element}
     * @return {String}
     */
    __describeAttributes(element) {
      return [...element.attributes]
        // The version of the schema of a note in Zotero, and the numbers of ordinary lists, say nothing about the content
        .filter(({ name, value }) => name !== "data-schema-version" && value !== "" && !(name === "start" && value === "1"))
        // Zotero adds it to all links
        .filter(({ name }) => !(element.nodeName === "A" && ["rel", "target"].includes(name)))
        .map(({ name, value }) => ` ${name}=${JSON.stringify(value)}`)
        .sort()
        .join("");
    }
  }
});
