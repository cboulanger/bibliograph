/**
 * Changes of Markdown texts that the buttons and keys of the editor make. Knows nothing about widgets.
 *
 * All methods receive the text and the selection, and return an edit: `insert` replaces what is between `from` and `to`, and
 * `start` and `end` are the selection afterwards.
 */
qx.Class.define("qxl.mdeditor.Text", {
  type: "static",

  statics: {
    /** Begin of an entry of a list: indentation, mark, space */
    __ENTRY: /^([ \t]*)([-*+]|\d{1,9}[.)])[ \t]/,

    /**
     * Puts marks around the selection, or removes them
     *
     * @param text {String}
     * @param start {Integer}
     * @param end {Integer}
     * @param mark {String} for example `**`
     * @return {Map}
     */
    toggleMark(text, start, end, mark) {
      const { length } = mark;
      const isInner = (from, to) => text.slice(from - length, from) === mark && text.slice(to, to + length) === mark;
      // One asterisk is also a part of two, so `*` must not be found in `**`
      const isPart = (from, to) => length === 1 && text[from - 2] === mark && text[to + 1] === mark && text[from - 3] !== mark;
      if (start >= length && isInner(start, end) && !isPart(start, end)) {
        return { from: start - length, to: end + length, insert: text.slice(start, end), start: start - length, end: end - length };
      }
      // Marks beside a space have no effect
      const selected = text.slice(start, end);
      const inner = selected.trim();
      const before = inner ? selected.indexOf(inner) : 0;
      const from = start + before;
      const to = inner ? from + inner.length : end;
      return { from, to, insert: mark + text.slice(from, to) + mark, start: from + length, end: to + length };
    },

    /**
     * Puts a prefix before the selected lines, or removes it if all of them have it
     *
     * @param text {String}
     * @param start {Integer}
     * @param end {Integer}
     * @param prefix {String} for example `> `. `1. ` counts the lines
     * @return {Map}
     */
    togglePrefix(text, start, end, prefix) {
      const from = text.lastIndexOf("\n", start - 1) + 1;
      const next = text.indexOf("\n", Math.max(start, end - 1));
      const to = next < 0 ? text.length : next;
      const lines = text.slice(from, to).split("\n");
      const isNumber = prefix === "1. ";
      const length = line => (isNumber ? (/^\d{1,9}\. /.exec(line)?.[0].length ?? 0) : line.startsWith(prefix) ? prefix.length : 0);
      const isSet = lines.every(line => length(line) > 0);
      const insert = lines.map((line, index) => (isSet ? line.slice(length(line)) : (isNumber ? `${index + 1}. ` : prefix) + line)).join("\n");
      const isPoint = start === end && lines.length === 1;
      const point = Math.max(from, start + insert.length - (to - from));
      return { from, to, insert, start: isPoint ? point : from, end: isPoint ? point : from + insert.length };
    },

    /**
     * Changes the level of the heading in the first selected line: none, 1, 2, 3, and none again
     *
     * @param text {String}
     * @param start {Integer}
     * @return {Map}
     */
    changeHeading(text, start) {
      const from = text.lastIndexOf("\n", start - 1) + 1;
      const old = /^#{1,6} /.exec(text.slice(from, from + 8))?.[0] ?? "";
      const level = old ? old.length - 1 : 0;
      const insert = level >= 3 ? "" : `${"#".repeat(level + 1)} `;
      const point = Math.max(from + insert.length, start + insert.length - old.length);
      return { from, to: from + old.length, insert, start: point, end: point };
    },

    /**
     * Turns the selection into a link. The address is selected, so that the user can write it
     *
     * @param text {String}
     * @param start {Integer}
     * @param end {Integer}
     * @return {Map}
     */
    insertLink(text, start, end) {
      const selected = text.slice(start, end);
      const address = "https://";
      if (/^https?:\/\/\S+$/.test(selected)) {
        return { from: start, to: end, insert: `[](${selected})`, start: start + 1, end: start + 1 };
      }
      const point = start + selected.length + 3;
      return { from: start, to: end, insert: `[${selected}](${address})`, start: point, end: point + address.length };
    },

    /**
     * What Enter does in a list: it continues the list, or ends it if the entry is empty
     *
     * @param text {String}
     * @param start {Integer}
     * @param end {Integer}
     * @return {Map|null} null if this is no list
     */
    continueList(text, start, end) {
      const from = text.lastIndexOf("\n", start - 1) + 1;
      const line = text.slice(from, start);
      const entry = this.__ENTRY.exec(line);
      if (!entry) {
        return null;
      }
      const [begin, indent, mark] = entry;
      if (line.length === begin.length) {
        return { from, to: end, insert: "", start: from, end: from };
      }
      const next = /\d/.test(mark) ? `${parseInt(mark, 10) + 1}${mark.at(-1)}` : mark;
      const insert = `\n${indent}${next} `;
      return { from: start, to: end, insert, start: start + insert.length, end: start + insert.length };
    }
  }
});
